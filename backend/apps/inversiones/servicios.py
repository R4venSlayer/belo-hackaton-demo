"""Fondos: catálogo, simulación, órdenes con horario de corte y T+n, y posiciones (docs/contratos_api.md §14).

Nada se ejecuta solo: cada orden la pide la persona desde la PWA. Después, el precio y la liquidación
siguen las reglas del fondo (concertar y liquidar no son decisiones, son el calendario).
- Suscripción: el efectivo sale de la cuenta USD al pedir. Las cuotapartes se fijan al concertar y se
  suman a la posición al liquidar.
- Rescate: las cuotapartes se restan de la posición al concertar; el efectivo entra al liquidar (T+n hábiles).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from django.db import connection, transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.cuentas.errores import ErrorNegocio
from apps.cuentas.models import Usuario
from apps.operaciones.models import Operacion
from apps.operaciones.servicios import SaldoInsuficiente, asentar

from . import valores
from .models import PERFILES, Fondo, OrdenFondo, PosicionFondo, ValorCuota

D = Decimal
Q2, Q6 = D("0.01"), D("0.000001")
ABIERTAS = ("pendiente", "concertada")


def q2(x) -> Decimal:
    return D(x).quantize(Q2, rounding=ROUND_HALF_UP)


def q6(x) -> Decimal:
    return D(x).quantize(Q6, rounding=ROUND_HALF_UP)


def n(x) -> Decimal | None:
    return None if x is None else D(x)


def _error(codigo: str, mensaje: str, detalles: dict | None = None, status: int = 409) -> ErrorNegocio:
    return ErrorNegocio(mensaje, code=codigo, detalles=detalles, status=status)


def perfil_inversor(usuario: Usuario) -> str | None:
    from apps.credito.models import PerfilFinanciero

    return PerfilFinanciero.objects.filter(usuario=usuario).values_list("perfil_inversor", flat=True).first()


def compatible(fondo: Fondo, perfil: str | None) -> bool | None:
    if perfil is None:
        return None
    return PERFILES.index(perfil) >= PERFILES.index(fondo.perfil_minimo)


# ---------- Catálogo ----------
def _rendimiento(fondo: Fondo, actual: ValorCuota | None, dias: int) -> Decimal | None:
    if actual is None:
        return None
    antes = ValorCuota.objects.filter(fondo=fondo, fecha__lte=actual.fecha - timedelta(days=dias)).order_by("-fecha").first()
    return None if antes is None else q6(actual.valor / antes.valor - 1)


def fondo_dict(fondo: Fondo, perfil: str | None) -> dict:
    v = valores.ultimo(fondo.codigo)
    return {
        "codigo": fondo.codigo, "nombre": fondo.nombre, "tipo": fondo.tipo, "moneda": fondo.moneda_id,
        "riesgo": fondo.riesgo, "perfil_minimo": fondo.perfil_minimo, "descripcion": fondo.descripcion,
        "honorarios_anual": n(fondo.honorarios_anual), "comision_suscripcion": n(fondo.comision_suscripcion),
        "comision_rescate": n(fondo.comision_rescate), "dias_rescate_penalizado": fondo.dias_rescate_penalizado,
        "dias_liquidacion": fondo.dias_liquidacion, "hora_corte": fondo.hora_corte.strftime("%H:%M"),
        "zona_horaria": fondo.zona_horaria, "minimo": n(fondo.minimo),
        "valor_cuota": n(v.valor) if v else None, "fecha": v.fecha.isoformat() if v else None,
        "fuente": v.fuente if v else None,
        "rendimiento_30d": _rendimiento(fondo, v, 30), "rendimiento_1a": _rendimiento(fondo, v, 365),
        "compatible_con_perfil": compatible(fondo, perfil),
    }


def catalogo(usuario: Usuario) -> dict:
    perfil = perfil_inversor(usuario)
    return {"perfil_inversor": perfil, "fondos": [fondo_dict(f, perfil) for f in Fondo.objects.filter(activo=True)]}


def serie(fondo: Fondo, desde: date | None) -> dict:
    ultimo = valores.ultimo(fondo.codigo)
    if ultimo is None:
        return {"fondo": fondo.codigo, "serie": []}
    desde = desde or ultimo.fecha - timedelta(days=365)
    filas = ValorCuota.objects.filter(fondo=fondo, fecha__gte=desde, fecha__lte=ultimo.fecha).order_by("fecha")
    return {"fondo": fondo.codigo, "serie": [{"fecha": v.fecha.isoformat(), "valor": n(v.valor)} for v in filas]}


# ---------- Calendario de la orden ----------
def fechas(fondo: Fondo, momento: datetime | None = None) -> tuple[date, date]:
    """Concertación: hoy si es hábil y antes del corte; si no, el siguiente día hábil. Liquidación: T+n hábiles."""
    local = (momento or timezone.now()).astimezone(valores.ZONA)
    dia = local.date()
    if not (valores.habil(dia) and local.time() < fondo.hora_corte):
        dia = valores.siguiente_habil(dia)
    return dia, valores.sumar_habiles(dia, fondo.dias_liquidacion)


# ---------- Posición y comisión de rescate ----------
def posicion(usuario: Usuario, fondo: Fondo) -> PosicionFondo | None:
    return PosicionFondo.objects.filter(usuario=usuario, fondo=fondo).first()


def disponible(usuario: Usuario, fondo: Fondo) -> Decimal:
    """Cuotapartes que se pueden rescatar: la posición menos los rescates pedidos que todavía no se concertaron."""
    p = posicion(usuario, fondo)
    reservadas = OrdenFondo.objects.filter(usuario=usuario, fondo=fondo, tipo="rescate", estado="pendiente") \
        .aggregate(s=Sum("cuotapartes"))["s"] or D(0)
    return max(D(0), (p.cuotapartes if p else D(0)) - reservadas)


def cuotapartes_penalizadas(usuario: Usuario, fondo: Fondo, cuotapartes: Decimal, concertacion: date,
                            excluir=None) -> Decimal:
    """Las que tienen menos de `dias_rescate_penalizado` días. Se rescatan primero las más antiguas (FIFO)."""
    if not fondo.comision_rescate or not fondo.dias_rescate_penalizado:
        return D(0)
    limite = concertacion - timedelta(days=fondo.dias_rescate_penalizado)
    lotes = list(OrdenFondo.objects.filter(usuario=usuario, fondo=fondo, tipo="suscripcion", estado="liquidada")
                 .order_by("fecha_concertacion").values_list("fecha_concertacion", "cuotapartes"))
    rescatadas = OrdenFondo.objects.filter(usuario=usuario, fondo=fondo, tipo="rescate", estado__in=ABIERTAS + ("liquidada",))
    if excluir is not None:
        rescatadas = rescatadas.exclude(pk=excluir)
    consumidas = rescatadas.filter(estado__in=("concertada", "liquidada")).aggregate(s=Sum("cuotapartes"))["s"] or D(0)
    jovenes, restante = D(0), cuotapartes
    for fecha, cp in lotes:
        usar = min(cp, consumidas)
        consumidas -= usar
        libres = cp - usar
        if libres <= 0 or restante <= 0:
            continue
        tomadas = min(libres, restante)
        restante -= tomadas
        if fecha > limite:
            jovenes += tomadas
    return jovenes


def comision_rescate(fondo: Fondo, penalizadas: Decimal, valor_cuota: Decimal) -> Decimal:
    return q2(penalizadas * valor_cuota * fondo.comision_rescate)


# ---------- Simular ----------
def _cuotapartes_rescate(usuario: Usuario, fondo: Fondo, monto, cuotapartes, total, referencia: Decimal | None) -> Decimal:
    if total:
        cp = disponible(usuario, fondo)
    elif cuotapartes is not None:
        cp = q6(cuotapartes)
    else:
        if referencia is None:
            raise _error("estado_invalido", "El fondo todavía no tiene valor cuota.")
        cp = (D(monto) / referencia).quantize(Q6, rounding=ROUND_DOWN)
    if cp <= 0:
        raise _error("posicion_insuficiente", "No tienes cuotapartes para rescatar en este fondo.")
    if cp > disponible(usuario, fondo):
        raise _error("posicion_insuficiente", "Quieres rescatar más de lo que tienes en este fondo.",
                     {"disponible": n(disponible(usuario, fondo))})
    return cp


def simular(usuario: Usuario, fondo: Fondo, tipo: str, monto=None, cuotapartes=None, total=False) -> dict:
    concertacion, liquidacion = fechas(fondo)
    ref = valores.ultimo(fondo.codigo)
    referencia = ref.valor if ref else None
    if tipo == "suscripcion":
        monto = q2(monto)
        comision = q2(monto * fondo.comision_suscripcion)
        estimadas = q6(monto / referencia) if referencia else None
    else:
        cp = _cuotapartes_rescate(usuario, fondo, monto, cuotapartes, total, referencia)
        penalizadas = cuotapartes_penalizadas(usuario, fondo, cp, concertacion)
        comision = comision_rescate(fondo, penalizadas, referencia) if referencia else D(0)
        estimadas, monto = cp, q2(cp * referencia) if referencia else None
    return {"fondo": fondo.codigo, "tipo": tipo, "monto_estimado": n(monto), "comision": n(comision),
            "fecha_concertacion": concertacion.isoformat(), "fecha_liquidacion": liquidacion.isoformat(),
            "cuotapartes_estimadas": n(estimadas), "valor_cuota_referencia": n(referencia),
            "fecha_valor_referencia": ref.fecha.isoformat() if ref else None,
            "aviso": "El precio se conoce al cierre del día de concertación: las cifras son estimadas."}


# ---------- Órdenes ----------
def orden_dict(o: OrdenFondo) -> dict:
    return {"orden_id": str(o.id), "fondo": o.fondo_id, "tipo": o.tipo, "estado": o.estado, "monto": n(o.monto),
            "cuotapartes": n(o.cuotapartes), "valor_cuota": n(o.valor_cuota), "comision": n(o.comision),
            "solicitada_en": o.solicitada_en, "fecha_concertacion": o.fecha_concertacion.isoformat(),
            "fecha_liquidacion": o.fecha_liquidacion.isoformat(),
            "operacion_id": str(o.operacion_id) if o.operacion_id else None}


def _mismos_datos(o: OrdenFondo, fondo: Fondo, tipo: str, monto, cuotapartes, total) -> bool:
    if o.fondo_id != fondo.codigo or o.tipo != tipo:
        return False
    if tipo == "suscripcion":
        return o.monto == q2(monto)
    return total or (cuotapartes is not None and o.cuotapartes == q6(cuotapartes)) or monto is not None


def crear_orden(usuario: Usuario, fondo: Fondo, tipo: str, clave: str, monto=None, cuotapartes=None, total=False,
                acepta_riesgo=False) -> dict:
    with transaction.atomic():
        previa = OrdenFondo.objects.filter(usuario=usuario, clave_idempotencia=clave).first()
        if previa:
            if not _mismos_datos(previa, fondo, tipo, monto, cuotapartes, total):
                raise _error("clave_repetida_otros_datos", "Esa clave de idempotencia ya se usó con otros datos.")
            return orden_dict(previa)
        if Operacion.objects.filter(usuario=usuario, clave_idempotencia=clave).exists():
            raise _error("clave_repetida_otros_datos", "Esa clave de idempotencia ya se usó con otros datos.")
        if not fondo.activo:
            raise _error("estado_invalido", "Este fondo no recibe órdenes.")
        concertacion, liquidacion = fechas(fondo)
        ahora = timezone.now()

        if tipo == "suscripcion":
            perfil = perfil_inversor(usuario)
            if not compatible(fondo, perfil) and not acepta_riesgo:
                raise _error("perfil_no_compatible",
                             f"Este fondo es para un perfil {fondo.perfil_minimo} y el tuyo es {perfil or 'sin definir'}. "
                             "Si quieres invertir igual, confirma que entiendes el riesgo.",
                             {"perfil_inversor": perfil, "perfil_minimo": fondo.perfil_minimo})
            monto = q2(monto)
            if monto < fondo.minimo:
                raise _error("bajo_minimo", f"El mínimo de este fondo es {q2(fondo.minimo)} USD.",
                             {"minimo": n(fondo.minimo)}, status=400)
            comision = q2(monto * fondo.comision_suscripcion)
            op = Operacion.objects.create(
                id=uuid.uuid4(), usuario=usuario, tipo="suscripcion", estado="completada", monto_origen=monto,
                moneda_origen_id="USD", monto_usd=monto, comision_usd=comision, categoria_id="inversiones",
                descripcion=f"Suscripción a {fondo.nombre}"[:200], clave_idempotencia=clave, fecha=ahora,
                completada_en=ahora)
            asentar(op, usuario.cuenta("USD"), -(monto + comision))   # SaldoInsuficiente si no alcanza
            orden = OrdenFondo.objects.create(
                usuario=usuario, fondo=fondo, tipo="suscripcion", monto=monto, comision=comision, operacion=op,
                solicitada_en=ahora, fecha_concertacion=concertacion, fecha_liquidacion=liquidacion,
                clave_idempotencia=clave)
        else:
            ref = valores.ultimo(fondo.codigo)
            cp = _cuotapartes_rescate(usuario, fondo, monto, cuotapartes, total, ref.valor if ref else None)
            orden = OrdenFondo.objects.create(
                usuario=usuario, fondo=fondo, tipo="rescate", cuotapartes=cp, solicitada_en=ahora,
                fecha_concertacion=concertacion, fecha_liquidacion=liquidacion, clave_idempotencia=clave)
    procesar(usuario)
    orden.refresh_from_db()
    return orden_dict(orden)


# ---------- Concertar y liquidar (calendario del fondo) ----------
def _mover_posicion(orden: OrdenFondo, cuotapartes: Decimal, costo: Decimal) -> None:
    """Suma (o resta) cuotapartes y costo a la posición; la crea con la primera suscripción liquidada."""
    with connection.cursor() as cur:
        cur.execute("""UPDATE mandale.posicion_fondo
                       SET cuotapartes = cuotapartes + %s, costo_total = GREATEST(costo_total + %s, 0), actualizado_en = now()
                       WHERE usuario_id = %s AND fondo = %s""", [cuotapartes, costo, orden.usuario_id, orden.fondo_id])
        if cur.rowcount == 0:
            cur.execute("INSERT INTO mandale.posicion_fondo (usuario_id, fondo, cuotapartes, costo_total) "
                        "VALUES (%s, %s, %s, %s)", [orden.usuario_id, orden.fondo_id, cuotapartes, costo])


def _concertar(orden: OrdenFondo, vc: Decimal) -> None:
    fondo = orden.fondo
    if orden.tipo == "suscripcion":
        cuotapartes = (orden.monto / vc).quantize(Q6, rounding=ROUND_DOWN)
        OrdenFondo.objects.filter(pk=orden.pk).update(estado="concertada", valor_cuota=vc, cuotapartes=cuotapartes)
        return
    p = posicion(orden.usuario, fondo)
    cp = min(orden.cuotapartes, p.cuotapartes if p else D(0))
    penalizadas = cuotapartes_penalizadas(orden.usuario, fondo, cp, orden.fecha_concertacion, excluir=orden.pk)
    bruto = q2(cp * vc)
    costo = q6(p.costo_total * cp / p.cuotapartes) if p and p.cuotapartes else D(0)
    OrdenFondo.objects.filter(pk=orden.pk).update(estado="concertada", valor_cuota=vc, cuotapartes=cp, monto=bruto,
                                                  comision=comision_rescate(fondo, penalizadas, vc))
    _mover_posicion(orden, -cp, -costo)


def _liquidar(orden: OrdenFondo) -> None:
    ahora = timezone.now()
    if orden.tipo == "suscripcion":
        _mover_posicion(orden, orden.cuotapartes, orden.monto)
        OrdenFondo.objects.filter(pk=orden.pk).update(estado="liquidada")
        return
    op = Operacion.objects.create(
        id=uuid.uuid4(), usuario=orden.usuario, tipo="rescate", estado="completada", monto_origen=orden.monto,
        moneda_origen_id="USD", monto_usd=orden.monto, comision_usd=orden.comision, categoria_id="inversiones",
        descripcion=f"Rescate de {orden.fondo.nombre}"[:200], clave_idempotencia=f"rescate-{orden.id}"[:64],
        fecha=ahora, completada_en=ahora)
    asentar(op, orden.usuario.cuenta("USD"), orden.monto - orden.comision)
    OrdenFondo.objects.filter(pk=orden.pk).update(estado="liquidada", operacion=op)
    from apps.telegram import avisos

    avisos.notificar_rescate_disponible(orden)


def procesar(usuario: Usuario | None = None) -> int:
    """Concierta las órdenes cuyo valor cuota ya se publicó y liquida las que llegaron a su fecha. Idempotente."""
    hoy = valores.ahora_local().date()
    hechas = 0
    ordenes = OrdenFondo.objects.filter(estado__in=ABIERTAS).select_related("fondo", "usuario")
    if usuario is not None:
        ordenes = ordenes.filter(usuario=usuario)
    for orden in ordenes.order_by("fecha_concertacion", "solicitada_en"):
        with transaction.atomic():
            orden = OrdenFondo.objects.select_for_update().select_related("fondo", "usuario").get(pk=orden.pk)
            if orden.estado == "pendiente":
                v = valores.valor(orden.fondo_id, orden.fecha_concertacion)
                if v is None:
                    continue
                _concertar(orden, v.valor)
                orden.refresh_from_db()
                hechas += 1
            if orden.estado == "concertada" and orden.fecha_liquidacion <= hoy and valores.publicado(orden.fecha_concertacion):
                _liquidar(orden)
                hechas += 1
    return hechas


# ---------- Mis inversiones ----------
def mis_inversiones(usuario: Usuario) -> dict:
    procesar(usuario)
    posiciones, total = [], D(0)
    for p in PosicionFondo.objects.filter(usuario=usuario, cuotapartes__gt=0).select_related("fondo"):
        v = valores.ultimo(p.fondo_id)
        vc = v.valor if v else D(0)
        valorizacion = q2(p.cuotapartes * vc)
        ganancia = valorizacion - q2(p.costo_total)
        total += valorizacion
        posiciones.append({
            "fondo": p.fondo_id, "nombre": p.fondo.nombre, "cuotapartes": n(p.cuotapartes), "valor_cuota": n(vc),
            "fecha_valor": v.fecha.isoformat() if v else None, "valorizacion": n(valorizacion),
            "costo": n(q2(p.costo_total)), "ganancia": n(ganancia),
            "ganancia_pct": n(q6(ganancia / p.costo_total)) if p.costo_total else None,
            "disponible": n(disponible(usuario, p.fondo))})
    abiertas = OrdenFondo.objects.filter(usuario=usuario, estado__in=ABIERTAS).select_related("fondo")
    por_liquidar = sum((o.monto - o.comision for o in abiertas if o.tipo == "rescate" and o.estado == "concertada"), D(0))
    return {"posiciones": posiciones, "ordenes_pendientes": [orden_dict(o) for o in abiertas.order_by("solicitada_en")],
            "total_usd": n(total), "por_liquidar_usd": n(q2(por_liquidar)),
            "aviso": "Los fondos no garantizan rendimiento: el valor cuota puede bajar."}
