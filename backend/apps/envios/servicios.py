"""Módulo 2: envío seguro (docs/contratos_api.md §7) sobre el modelo de datos (operacion, asiento, evaluacion_riesgo).

Flujo: cotizar → evaluar (operación `pendiente` + evaluación) → según el nivel:
  bajo  → confirmar
  medio → proposito (recalcula) → confirmar
  alto  → esperar (pausada 15 min) → confirmar | parcial | cancelar
Nada se ejecuta solo. Confirmar y parcial mueven plata en una sola transacción (asientos + proveedor).
"""
from __future__ import annotations

import hashlib
from datetime import timedelta
from decimal import ROUND_CEILING, Decimal
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.cuentas.destinatarios import clave_pego
from apps.cuentas.errores import ErrorNegocio
from apps.cuentas.models import Destinatario, Dispositivo, Usuario
from apps.operaciones.models import Operacion
from apps.operaciones.servicios import SaldoInsuficiente, asentar
from apps.proveedor.integraciones.feriados import sumar_dias_habiles
from apps.proveedor.sandbox import proveedor
from apps.proveedor.tasas import obtener_tasa
from apps.proveedor.titulares import estado_red
from apps.referencia import consultas
from apps.riesgo import perfil as perfil_riesgo
from apps.riesgo.models import EvaluacionRiesgo
from apps.riesgo.reglas import PARCIAL_MAXIMO_USD, VERSION_REGLAS, Evaluacion, Perfil, evaluar as evaluar_riesgo
from apps.telegram import avisos

from .dominio.cotizacion import (BANCO_FIJO_USD, BANCO_SPREAD, DECIMALES, MARGEN_CAMBIO, Cotizacion,
                                 cotizar as cotizar_rutas, q, tasa_cruzada)
from .dominio.paises import PAISES

VIGENCIA_PENDIENTE = timedelta(minutes=30)
DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


def n(valor) -> Decimal | None:
    """Montos como número JSON (contrato §1)."""
    return None if valor is None else Decimal(valor)


# ---------- Errores del contrato §3 ----------
class FaltaProposito(ErrorNegocio):
    default_code = "falta_proposito"
    default_detail = "Antes de confirmar, cuéntanos para qué es esta plata."


class EnPausa(ErrorNegocio):
    default_code = "en_pausa"
    default_detail = "Este envío está en pausa de seguridad."


class EstadoInvalido(ErrorNegocio):
    default_code = "estado_invalido"
    default_detail = "Esta acción no está permitida en el estado actual del envío."


class ClaveRepetida(ErrorNegocio):
    default_code = "clave_repetida_otros_datos"
    default_detail = "Esa clave de idempotencia ya se usó con otros datos."


class EnvioFallido(ErrorNegocio):
    status_code = 502
    default_code = "envio_fallido"
    default_detail = "El envío no se pudo completar. No se movió tu plata."


# ---------- Utilidades ----------
def hora_brasil() -> int:
    return timezone.now().astimezone(ZoneInfo("America/Sao_Paulo")).hour


def llega_bancaria(pais: str) -> tuple[str, str]:
    hoy = timezone.now().astimezone(ZoneInfo(PAISES[pais]["zona"])).date()
    dia = sumar_dias_habiles(pais, hoy, 1)
    return "1 día hábil", f"{DIAS[dia.weekday()]} {dia:%d/%m}"


def tasa_vigente(moneda: str) -> Decimal:
    """Tasa de mandale.tasa_cambio (v_tasa_vigente), la misma de los saldos; si no hay, la del proveedor."""
    fila = consultas.una("tasa_vigente", moneda=moneda)
    return Decimal(fila["unidades_por_usd"]) if fila else obtener_tasa(moneda).referencia


def tasa_origen(moneda: str) -> Decimal:
    """Unidades de la moneda de origen por 1 USD (USD = 1), de la base (A1)."""
    return Decimal("1") if moneda == "USD" else tasa_vigente(moneda)


def cotizacion(destinatario: Destinatario, monto: Decimal, modo: str,
               moneda_origen: str = "USD") -> tuple[Cotizacion, str, object]:
    pais = destinatario.pais_id
    tasa = obtener_tasa(destinatario.moneda_id)
    texto, fecha = llega_bancaria(pais)
    # M3: tasa cruzada origen → destino; el único margen lo aplica cotizar (MARGEN_CAMBIO, DM4).
    cot = cotizar_rutas(monto=monto, modo=modo, pais=pais, tasa_origen=tasa_origen(moneda_origen),
                        tasa_destino=tasa.referencia, moneda_origen=moneda_origen, estado_red=estado_red(pais),
                        hora_brasil=hora_brasil(), llega_bancaria=texto)
    return cot, fecha, tasa


def plan_recarga(usuario: Usuario, necesario_usd: Decimal) -> dict:
    """Recarga desde la moneda local de la persona para cubrir monto + comisión (contrato §7.2)."""
    saldo = usuario.cuenta("USD").saldo
    falta = max(Decimal("0"), q(Decimal(necesario_usd) - saldo, 2, ROUND_CEILING))
    moneda = usuario.pais_residencia.moneda_local_id
    tasa = tasa_vigente(moneda)
    # DM5: la recarga lleva el mismo margen que una conversión (7.11); se redondea hacia arriba.
    monto_local = q(falta * tasa / (1 - MARGEN_CAMBIO), DECIMALES.get(moneda, 2), ROUND_CEILING)
    return {"necesaria": falta > 0, "usd": falta, "desde_moneda": moneda, "monto_local": monto_local, "tasa": tasa}


def _recarga_dict(r: dict) -> dict:
    return {"necesaria": r["necesaria"], "usd": n(r["usd"]), "desde_moneda": r["desde_moneda"],
            "monto_local": n(r["monto_local"]), "tasa": n(r["tasa"])}


# ---------- §7.2 Cotizar ----------
def _sin_recarga(usuario: Usuario) -> dict:
    """Con origen distinto de USD no hay recarga (DM1)."""
    moneda = usuario.pais_residencia.moneda_local_id
    return {"necesaria": False, "usd": Decimal("0"), "desde_moneda": moneda, "monto_local": Decimal("0"),
            "tasa": tasa_vigente(moneda)}


def cotizar(usuario: Usuario, destinatario: Destinatario, monto: Decimal, modo: str, moneda_origen: str = "USD") -> dict:
    cuenta_origen = usuario.cuenta_existente(moneda_origen)  # 400 si no tiene esa cuenta; nunca la crea
    cot, fecha_bancaria, tasa = cotizacion(destinatario, monto, modo, moneda_origen)
    rec = cot.ruta(None) or cot.rutas[0]
    rutas = []
    for r in cot.rutas:
        d = {"ruta": r.ruta, "comision_usd": n(r.comision_usd), "monto_destino": n(r.monto_destino),
             "total_debitado_usd": n(cot.monto_usd + r.comision_usd),
             "llega_en": r.llega_en, "recomendada": r.recomendada,
             "comision_origen": n(r.comision_origen), "debito_origen": n(r.debito_origen),
             "costo_total_usd": n(r.costo_total_usd), "ahorro_banco_usd": n(r.ahorro_banco_usd)}
        if not r.disponible:
            d["disponible"] = False
        if r.avisos:
            d["avisos"] = r.avisos
        if r.ruta == "transferencia_bancaria":
            d["llega_el"] = fecha_bancaria
        rutas.append(d)
    recarga = plan_recarga(usuario, cot.monto_usd + rec.comision_usd) if moneda_origen == "USD" else _sin_recarga(usuario)
    return {
        "monto_usd": n(cot.monto_usd), "moneda_destino": cot.moneda_destino, "tasa": n(cot.tasa),
        "moneda_origen": moneda_origen, "monto_origen": n(cot.monto_origen),
        "tasa_mercado": n(q(cot.tasa_mercado, 6)), "tasa_aplicada": n(cot.tasa),
        "costo_total_usd": {"total": n(rec.costo_total_usd), "comision_usd": n(rec.comision_usd),
                            "cambio_usd": n(cot.cambio_usd)},
        "rutas": rutas,
        "saldo_usd": n(usuario.cuenta("USD").saldo), "saldo_origen": n(cuenta_origen.saldo),
        "recarga": _recarga_dict(recarga),
        "referencia_banco_tradicional": {"costo_usd": n(cot.referencia_costo_usd), "llega_en": "2 a 3 días", "supuesto": True},
        "fuente_tasa": {"fuente": tasa.fuente, "en_vivo": tasa.en_vivo},
    }


# ---------- Moneda de origen de una operación (M3) ----------
def _snapshot_origen(op: Operacion) -> dict:
    """Tasas guardadas al evaluar (de la operación o, en un parcial, de la original)."""
    fuente = op.operacion_padre if op.operacion_padre_id and op.operacion_padre.tipo == "envio" else op
    primera = fuente.evaluaciones.order_by("creado_en").first()
    return primera.perfil_snapshot if primera else {}


def tasa_origen_de(op: Operacion) -> Decimal:
    if op.moneda_origen_id == "USD":
        return Decimal("1")
    guardada = _snapshot_origen(op).get("tasa_origen")
    return Decimal(guardada) if guardada else tasa_vigente(op.moneda_origen_id)


def comision_origen_de(op: Operacion) -> Decimal:
    """La comisión en la moneda de origen (DM2), con la tasa con la que se evaluó."""
    if op.moneda_origen_id == "USD":
        return op.comision_usd
    return q(op.comision_usd * tasa_origen_de(op), DECIMALES.get(op.moneda_origen_id, 2))


def costo_total_usd_de(op: Operacion) -> Decimal:
    margen = MARGEN_CAMBIO if op.moneda_origen_id != op.moneda_destino_id else Decimal("0")
    return op.comision_usd + q(op.monto_usd * margen, 2)


def _campos_origen(op: Operacion) -> dict:
    return {"moneda_origen": op.moneda_origen_id, "monto_origen": n(op.monto_origen),
            "debito_origen": n(op.monto_origen + comision_origen_de(op)), "costo_total_usd": n(costo_total_usd_de(op))}


# ---------- Respuestas ----------
def _ultima(op: Operacion) -> EvaluacionRiesgo | None:
    return op.evaluaciones.order_by("-creado_en").first()


def _opciones(nivel: str, proposito: str | None) -> tuple[bool, list[str]]:
    if nivel == "bajo":
        return False, ["confirmar", "cancelar"]
    if nivel == "alto":
        return False, ["cancelar", "esperar", "parcial"]
    return (True, ["responder_proposito", "cancelar"]) if proposito is None else (False, ["confirmar", "cancelar"])


def riesgo_dict(ev: EvaluacionRiesgo) -> dict:
    pedir, opciones = _opciones(ev.nivel, ev.proposito)
    d = {"evaluacion_id": str(ev.id), "puntaje": ev.puntaje, "nivel": ev.nivel, "senales": ev.senales_texto,
         "pedir_proposito": pedir, "opciones": opciones}
    if ev.nivel == "alto":
        d["monto_parcial_max_usd"] = n(_parcial_maximo(ev))
    return d


def _ahorro_banco(op: Operacion) -> Decimal | None:
    """Diferencia entre la referencia bancaria y lo que pagó la persona (mínimo 0).

    Envíos evaluados con el cálculo de M2/M3 (tienen tasa_origen en el snapshot): se resta el costo total
    (comisión + cambio), igual que en la cotización. Operaciones de la semilla o anteriores: solo la comisión.
    """
    primera = op.evaluaciones.order_by("creado_en").first()
    snap = primera.perfil_snapshot if primera else {}
    banco = snap.get("banco_costo_usd")
    # Las operaciones de la semilla no tienen el snapshot; se usa la misma referencia
    # bancaria del producto (15 USD + 3 % del monto).
    referencia = Decimal(str(banco)) if banco is not None else BANCO_FIJO_USD + op.monto_usd * BANCO_SPREAD
    costo = costo_total_usd_de(op) if snap.get("tasa_origen") else op.comision_usd
    return max(Decimal("0"), referencia - costo)


def _parcial_maximo(ev: EvaluacionRiesgo) -> Decimal:
    promedio = ev.perfil_snapshot.get("promedio_usd")
    return min(PARCIAL_MAXIMO_USD, Decimal(str(promedio))).quantize(Decimal("0.01")) if promedio else PARCIAL_MAXIMO_USD


def detalle(op: Operacion) -> dict:
    ev = _ultima(op)
    primera = op.evaluaciones.order_by("creado_en").first()
    d = {
        "operacion_id": str(op.id), "estado": op.estado,
        "riesgo": riesgo_dict(ev) if ev else None,
        "resumen": {"monto_usd": n(op.monto_usd), "comision_usd": n(op.comision_usd),
                    "total_debitado_usd": n(op.monto_usd + op.comision_usd), "monto_destino": n(op.monto_destino),
                    "moneda_destino": op.moneda_destino_id, "recarga_usd": n(primera.perfil_snapshot.get("recarga_usd", 0) if primera else 0),
                    "ruta": op.ruta, "destinatario_id": str(op.destinatario_id),
                    "ahorro_banco_usd": n(_ahorro_banco(op)) if _ahorro_banco(op) is not None else None,
                    **_campos_origen(op)},
        # La clave es la del envío: permite confirmar desde otro dispositivo sin registro local.
        "clave_idempotencia": op.clave_idempotencia,
    }
    # Sin localStorage en la PWA: la fecha de la cotización y su vencimiento (30 min, §7.1) los da la API.
    d["creado_en"] = op.fecha
    if op.estado == "pendiente":
        d["vence_en"] = op.fecha + VIGENCIA_PENDIENTE
    if op.disponible_desde:
        d["disponible_desde"] = op.disponible_desde
    if op.completada_en:
        d["completada_en"] = op.completada_en
    return d


# ---------- §7.3 Evaluar ----------
@transaction.atomic
def evaluar(usuario: Usuario, *, destinatario_id, monto_usd: Decimal | None = None, ruta: str | None, recargar: bool,
            mensaje: str, senales: dict, clave_idempotencia: str, huella: str | None, moneda_origen: str = "USD",
            monto_origen: Decimal | None = None) -> tuple[dict, bool]:
    Usuario.objects.select_for_update().only("pk").get(pk=usuario.pk)
    monto = (monto_usd if monto_usd is not None else monto_origen) if moneda_origen == "USD" else monto_origen
    solicitud = {"destinatario_id": str(destinatario_id), "monto_usd": str(monto.normalize()),
                 "ruta": ruta, "recargar": recargar, "mensaje": mensaje,
                 "pego_cuenta": bool(senales.get("pego_cuenta")), "cambios_pestana": senales.get("cambios_pestana", 0)}
    if moneda_origen != "USD":  # sin moneda_origen la solicitud es la de siempre (idempotencia igual que antes)
        solicitud.pop("monto_usd")
        solicitud.update(moneda_origen=moneda_origen, monto_origen=str(monto.normalize()))
        recargar = False  # DM1: la recarga solo existe con origen USD
    previa = Operacion.objects.filter(usuario=usuario, clave_idempotencia=clave_idempotencia).first()
    if previa:
        primera = previa.evaluaciones.order_by("creado_en").first()
        if not primera or primera.perfil_snapshot.get("solicitud") != solicitud:
            raise ClaveRepetida()
        return detalle(previa), False

    dest = Destinatario.objects.filter(usuario=usuario, id=destinatario_id).first()
    if dest is None:
        raise ValidationError({"destinatario_id": ["No existe ese destinatario."]})
    if dest.estado != "activo":
        raise ValidationError({"destinatario_id": ["Este destinatario está bloqueado o reportado."]})

    usuario.cuenta_existente(moneda_origen)  # 400 si no tiene cuenta en esa moneda
    cot, _, _ = cotizacion(dest, monto, "envia", moneda_origen)
    elegida = cot.ruta(ruta)
    if elegida is None or not elegida.disponible:
        avisos_ruta = elegida.avisos if elegida else []
        raise ValidationError({"ruta": [avisos_ruta[0]["texto"] if avisos_ruta else "Esa ruta no está disponible ahora."]})

    huella_hash = hashlib.sha256(huella.encode()).hexdigest() if huella else None
    perfil = perfil_riesgo.armar_perfil(usuario.id, dest, huella_hash)
    pego = bool(not perfil.destinatario_conocido and cache.get(clave_pego(dest.id)))
    comportamiento = {"pego_cuenta": bool(senales.get("pego_cuenta")), "cambios_pestana": int(senales.get("cambios_pestana") or 0)}
    prob = perfil_riesgo.probabilidad_modelo({
        "monto_usd": cot.monto_usd,
        "ratio_promedio": (cot.monto_usd / perfil.promedio_usd) if perfil.promedio_usd else 0,
        "destinatario_nuevo": int(not perfil.destinatario_conocido),
        "minutos_desde_alta": perfil.minutos_desde_alta or 0,
        "pais_nuevo": int(perfil.n_envios > 0 and dest.pais_id not in perfil.paises_conocidos),
        "pego_cuenta": int(comportamiento["pego_cuenta"] or pego),
        "cambios_pestana": comportamiento["cambios_pestana"],
    })
    ev = evaluar_riesgo(monto_usd=cot.monto_usd, pais=dest.pais_id, perfil=perfil, comportamiento=comportamiento,
                        pego_identificador=pego, mensaje=mensaje, probabilidad_modelo=prob)

    ahora = timezone.now()
    with transaction.atomic():
        disp = None
        if huella_hash:
            disp, creado = Dispositivo.objects.get_or_create(usuario=usuario, huella_hash=huella_hash)
            if not creado:
                Dispositivo.objects.filter(pk=disp.pk).update(ultimo_uso=ahora)
        op = Operacion.objects.create(
            usuario=usuario, tipo="envio", estado="pendiente", monto_origen=cot.monto_origen, moneda_origen_id=moneda_origen,
            monto_destino=elegida.monto_destino, moneda_destino_id=cot.moneda_destino, monto_usd=cot.monto_usd,
            tasa_aplicada=cot.tasa, comision_usd=elegida.comision_usd, ruta=elegida.ruta, destinatario=dest,
            categoria_id="envios", descripcion=f"Envío a {dest.nombre}"[:200], mensaje=mensaje or None,
            dispositivo=disp, clave_idempotencia=clave_idempotencia, fecha=ahora,
        )
        recarga_usd = plan_recarga(usuario, cot.monto_usd + elegida.comision_usd)["usd"] if recargar else Decimal("0")
        _guardar_evaluacion(op, ev, perfil, {**comportamiento, "pego_identificador": pego},
                            contexto={"solicitud": solicitud, "recarga_usd": str(recarga_usd),
                                      "banco_costo_usd": str(cot.referencia_costo_usd),
                                      # M3: tasas con las que se cotizó (el débito al confirmar usa estas)
                                      "tasa_origen": str(tasa_origen(moneda_origen)),
                                      "tasa_destino": str(q(cot.tasa_mercado * tasa_origen(moneda_origen), 6)),
                                      "comision_origen": str(elegida.comision_origen)})
    op.refresh_from_db()
    return detalle(op), True


def _guardar_evaluacion(op: Operacion, ev: Evaluacion, perfil: Perfil, comportamiento: dict, proposito: str | None = None, contexto=None):
    return EvaluacionRiesgo.objects.create(
        operacion=op, puntaje=ev.puntaje, nivel=ev.nivel, reglas_cumplidas=ev.reglas, senales_texto=ev.senales,
        probabilidad_modelo=ev.probabilidad_modelo, version_reglas=VERSION_REGLAS, version_modelo=perfil_riesgo.version_modelo(),
        perfil_snapshot={**perfil.a_dict(), **(contexto or {})}, senales_comportamiento=comportamiento, proposito=proposito,
    )


# ---------- §7.4 Propósito ----------
def responder_proposito(op: Operacion, proposito: str) -> dict:
    ultima = _ultima(op)
    if op.estado != "pendiente" or ultima is None or ultima.nivel != "medio" or ultima.proposito is not None:
        raise EstadoInvalido("Solo se responde el propósito de un envío pendiente de riesgo medio.")
    s = ultima.perfil_snapshot
    perfil = Perfil(
        n_envios=s.get("n_envios", 0), promedio_usd=Decimal(str(s["promedio_usd"])) if s.get("promedio_usd") is not None else None,
        umbral_usd=Decimal(str(s.get("umbral_usd", 300))), paises_conocidos=s.get("paises_conocidos", []),
        destinatario_conocido=s.get("destinatario_conocido", False), minutos_desde_alta=s.get("minutos_desde_alta"),
        total_24h_destinatario_usd=Decimal(str(s.get("total_24h_destinatario_usd", 0))), dispositivo_conocido=s.get("dispositivo_conocido"),
        horas_desde_desembolso=s.get("horas_desde_desembolso"),
    )
    c = ultima.senales_comportamiento
    ev = evaluar_riesgo(monto_usd=op.monto_usd, pais=op.destinatario.pais_id, perfil=perfil, comportamiento=c,
                        pego_identificador=bool(c.get("pego_identificador")), mensaje=op.mensaje or "", proposito=proposito,
                        probabilidad_modelo=ultima.probabilidad_modelo)
    return riesgo_dict(_guardar_evaluacion(op, ev, perfil, c, proposito))


# ---------- Ejecución (confirmar y parcial) ----------
def _ejecutar(op: Operacion, recargar: bool) -> Operacion | None:
    """Débito (y recarga si hace falta) + proveedor, dentro de la transacción del llamador. Devuelve la recarga."""
    usuario = op.usuario
    moneda = op.moneda_origen_id
    cuenta = usuario.cuenta_existente(moneda)
    total = op.monto_origen + comision_origen_de(op)
    conversion = None
    if cuenta.saldo < total and moneda != "USD":  # DM1: sin recarga fuera de USD
        faltan = total - cuenta.saldo
        raise SaldoInsuficiente(detalles={"faltan": n(faltan), "moneda": moneda,
                                          "faltan_usd": n(q(faltan / tasa_origen_de(op), 2, ROUND_CEILING))})
    cuenta_usd = cuenta
    if cuenta_usd.saldo < total:
        if not recargar:
            falta = q(total - cuenta_usd.saldo)
            raise SaldoInsuficiente(detalles={"faltan_usd": n(falta), "faltan": n(falta), "moneda": "USD"})
        plan = plan_recarga(usuario, total)
        moneda = plan["desde_moneda"]
        local = usuario.cuentas.filter(moneda_id=moneda, tipo="principal").first()  # sin crear cuentas
        if moneda == "USD" or local is None or local.saldo < plan["monto_local"]:
            raise SaldoInsuficiente("Tampoco alcanza el saldo en tu moneda local para recargar.",
                                    detalles={"faltan_usd": n(plan["usd"])})
        ahora = timezone.now()
        conversion = Operacion.objects.create(
            usuario=usuario, tipo="conversion", estado="completada", monto_origen=plan["monto_local"], moneda_origen_id=moneda,
            monto_destino=plan["usd"], moneda_destino_id="USD", monto_usd=plan["usd"],
            # Convención del contrato: unidades de destino (USD) por 1 de origen, con el margen (DM5)
            tasa_aplicada=q(tasa_cruzada(plan["tasa"], Decimal("1"), True)[1], 6),
            categoria_id="conversiones", descripcion=f"Conversión {moneda} → USD", operacion_padre=op,
            dispositivo_id=op.dispositivo_id, clave_idempotencia=f"recarga-{op.id}"[:64], fecha=ahora, completada_en=ahora,
        )
        asentar(conversion, local, -plan["monto_local"])
        asentar(conversion, cuenta_usd, plan["usd"])
    asentar(op, cuenta, -total)
    resultado = proveedor().ejecutar(op)
    if not resultado.exito:
        raise EnvioFallido(resultado.detalle)
    Operacion.objects.filter(pk=op.pk).update(estado="completada", completada_en=timezone.now())
    if op.dispositivo_id:
        Dispositivo.objects.filter(pk=op.dispositivo_id).update(confiable=True)
    op.refresh_from_db()
    avisos.notificar_envio_entregado(op)
    return conversion


def _saldos(usuario: Usuario) -> dict:
    return {c.moneda_id: n(c.saldo) for c in usuario.cuentas.order_by("moneda")}


def resultado_confirmacion(op: Operacion) -> dict:
    conv = op.hijas.filter(tipo="conversion").first()
    return {
        "operacion_id": str(op.id), "estado": op.estado, "completada_en": op.completada_en,
        "monto_usd": n(op.monto_usd), "comision_usd": n(op.comision_usd),
        "total_debitado_usd": n(op.monto_usd + op.comision_usd),
        "ahorro_banco_usd": n(_ahorro_banco(op)) if _ahorro_banco(op) is not None else None,
        "monto_destino": n(op.monto_destino), "moneda_destino": op.moneda_destino_id,
        "recarga": {"operacion_id": str(conv.id), "usd": n(conv.monto_destino), "monto_local": n(conv.monto_origen)} if conv else None,
        "saldos": _saldos(op.usuario),
        **_campos_origen(op),
    }


def _verificar_clave(op: Operacion, clave: str) -> None:
    if clave != op.clave_idempotencia:
        raise ValidationError({"clave_idempotencia": ["No corresponde a este envío."]})


# ---------- §7.5 Confirmar ----------
def confirmar(op: Operacion, clave: str) -> dict:
    _verificar_clave(op, clave)
    if op.estado == "completada":
        return resultado_confirmacion(op)  # idempotente: misma clave, mismo resultado
    if op.estado not in ("pendiente", "pausada"):
        raise EstadoInvalido()
    ahora = timezone.now()
    if op.estado == "pendiente" and ahora > op.fecha + VIGENCIA_PENDIENTE:
        raise EstadoInvalido("La cotización venció (30 minutos). Vuelve a evaluar el envío.")
    ev = _ultima(op)
    if ev.nivel == "medio" and ev.proposito is None:
        raise FaltaProposito()
    if ev.nivel == "alto" and op.estado == "pendiente":
        raise EnPausa("Por seguridad, este envío necesita una pausa antes de confirmarse.", detalles={"opciones": ["cancelar", "esperar", "parcial"]})
    if op.estado == "pausada" and ahora < op.disponible_desde:
        raise EnPausa(detalles={"disponible_desde": op.disponible_desde.isoformat().replace("+00:00", "Z")})

    try:
        with transaction.atomic():
            bloqueada = Operacion.objects.select_for_update(of=("self",)).select_related("usuario", "destinatario").get(pk=op.pk)
            if bloqueada.estado not in ("pendiente", "pausada"):
                raise EstadoInvalido()
            primera = op.evaluaciones.order_by("creado_en").first()
            _ejecutar(bloqueada, primera.perfil_snapshot.get("solicitud", {}).get("recargar", False))
            EvaluacionRiesgo.objects.filter(pk=ev.pk).update(decision="confirmo")
    except EnvioFallido:
        Operacion.objects.filter(pk=op.pk).update(estado="fallida")
        raise
    op.refresh_from_db()
    return resultado_confirmacion(op)


# ---------- §7.6 Esperar ----------
def esperar(op: Operacion) -> dict:
    ev = _ultima(op)
    if op.estado not in ("pendiente", "pausada") or ev is None or ev.nivel != "alto":
        raise EstadoInvalido("Solo los envíos de riesgo alto pasan a pausa.")
    if op.estado == "pendiente":
        Operacion.objects.filter(pk=op.pk).update(
            estado="pausada", disponible_desde=timezone.now() + timedelta(seconds=settings.PAUSA_RIESGO_ALTO_SEGUNDOS))
        EvaluacionRiesgo.objects.filter(pk=ev.pk).update(decision="espero")
        op.refresh_from_db()
    return {"operacion_id": str(op.id), "estado": op.estado, "disponible_desde": op.disponible_desde}


# ---------- §7.7 Parcial ----------
def parcial(op: Operacion, monto_usd: Decimal, clave: str) -> dict:
    ev = _ultima(op)
    previa = Operacion.objects.filter(usuario=op.usuario, clave_idempotencia=clave).first()
    if previa:
        if previa.operacion_padre_id != op.id or previa.tipo != "envio" or previa.monto_usd != monto_usd:
            raise ClaveRepetida()
        return _resultado_parcial(previa, op)
    if op.estado not in ("pendiente", "pausada") or ev is None or ev.nivel != "alto":
        raise EstadoInvalido("El envío parcial es solo para envíos de riesgo alto pendientes o en pausa.")
    if op.hijas.filter(tipo="envio").exists():
        raise EstadoInvalido("Ya se envió una parte. El resto debe cumplir la pausa.")
    monto_usd = q(monto_usd)
    maximo = _parcial_maximo(ev)
    if monto_usd > maximo or monto_usd >= op.monto_usd:
        raise ValidationError({"monto_usd": [f"El envío parcial puede ser de hasta {maximo} USD."]})
    dec = op.moneda_destino.decimales
    ahora = timezone.now()
    with transaction.atomic():
        original = Operacion.objects.select_for_update(of=("self",)).select_related("usuario", "destinatario").get(pk=op.pk)
        # M3: la parte hereda la moneda de origen; el límite se compara en USD y se cobra en la moneda de origen.
        t_origen = tasa_origen_de(original)
        snap = _snapshot_origen(original)
        if snap.get("tasa_destino"):
            margen = MARGEN_CAMBIO if original.moneda_origen_id != original.moneda_destino_id else Decimal("0")
            tasa_exacta = Decimal(snap["tasa_destino"]) / t_origen * (1 - margen)
        else:  # operaciones anteriores a M3 (origen USD)
            tasa_exacta = original.tasa_aplicada
        dec_origen = DECIMALES.get(original.moneda_origen_id, 2)
        parte_origen = monto_usd if original.moneda_origen_id == "USD" else q(monto_usd * t_origen, dec_origen)
        resto_origen = original.monto_origen - parte_origen
        hija = Operacion.objects.create(
            usuario=original.usuario, tipo="envio", estado="pendiente", monto_origen=parte_origen,
            moneda_origen_id=original.moneda_origen_id,
            monto_destino=q(parte_origen * tasa_exacta, dec), moneda_destino_id=original.moneda_destino_id,
            # A13: la comisión se cobra una sola vez, en la parte enviada primero
            monto_usd=monto_usd, tasa_aplicada=original.tasa_aplicada, comision_usd=original.comision_usd, ruta=original.ruta,
            destinatario=original.destinatario, categoria_id="envios", descripcion=original.descripcion,
            mensaje=original.mensaje, dispositivo_id=original.dispositivo_id, operacion_padre=original,
            clave_idempotencia=clave, fecha=ahora,
        )
        _ejecutar(hija, recargar=False)
        resto = original.monto_usd - monto_usd
        Operacion.objects.filter(pk=original.pk).update(
            monto_origen=resto_origen, monto_usd=resto, monto_destino=q(resto_origen * tasa_exacta, dec),
            comision_usd=Decimal("0"), estado="pausada",
            disponible_desde=original.disponible_desde or ahora + timedelta(seconds=settings.PAUSA_RIESGO_ALTO_SEGUNDOS))
        EvaluacionRiesgo.objects.filter(pk=ev.pk).update(decision="envio_parcial")
    hija.refresh_from_db()
    op.refresh_from_db()
    return _resultado_parcial(hija, op)


def _resultado_parcial(hija: Operacion, resto: Operacion) -> dict:
    return {
        "parcial": {"operacion_id": str(hija.id), "estado": hija.estado, "monto_usd": n(hija.monto_usd),
                    "moneda_origen": hija.moneda_origen_id, "monto_origen": n(hija.monto_origen)},
        "resto": {"operacion_id": str(resto.id), "estado": resto.estado, "monto_usd": n(resto.monto_usd),
                  "moneda_origen": resto.moneda_origen_id, "monto_origen": n(resto.monto_origen),
                  "disponible_desde": resto.disponible_desde},
    }


# ---------- §7.8 Cancelar ----------
def cancelar(op: Operacion) -> dict:
    if op.estado not in ("pendiente", "pausada"):
        raise EstadoInvalido()
    ev = _ultima(op)
    Operacion.objects.filter(pk=op.pk).update(estado="cancelada")
    EvaluacionRiesgo.objects.filter(pk=ev.pk).update(decision="cancelo")
    return {"operacion_id": str(op.id), "estado": "cancelada", "estafa_evitada": ev.nivel in ("alto", "medio"),
            "monto_protegido_usd": n(op.monto_usd)}
