"""Crédito: simular, ofertar, aceptar (desembolso), pagar, precancelar y arrepentirse (docs/contratos_api.md §13).

Nada se ejecuta solo: cada operación la pide la persona desde la PWA, con su clave de idempotencia.
La pata de efectivo va al libro mayor (operacion + asiento); la deuda vive en credito y cuota.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from decimal import ROUND_CEILING, Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.cuentas.errores import ErrorNegocio
from apps.cuentas.models import Usuario
from apps.operaciones.models import Operacion
from apps.operaciones.servicios import SaldoInsuficiente, asentar

from . import motor
from .calculo import D, Q2, condiciones, cronograma_frances, punitorio, q2, q6, sumar_meses
from .models import Credito, Cuota, EvaluacionCredito, OfertaCredito, PagoCredito, ParametroPaisCredito

VIGENCIA_OFERTA = timedelta(hours=48)
ACTIVOS = ("vigente", "en_mora")


# ---------- Errores del contrato §13 ----------
class ErrorCredito(ErrorNegocio):
    status_code = 409


def _error(codigo: str, mensaje: str, detalles: dict | None = None, status: int = 409) -> ErrorNegocio:
    return ErrorCredito(mensaje, code=codigo, detalles=detalles, status=status)


def estado_invalido(mensaje: str) -> ErrorNegocio:
    return _error("estado_invalido", mensaje)


def clave_repetida() -> ErrorNegocio:
    return _error("clave_repetida_otros_datos", "Esa clave de idempotencia ya se usó con otros datos.")


def n(x) -> Decimal | None:
    return None if x is None else Decimal(x)


def hoy() -> date:
    return timezone.now().date()


# ---------- Perfil y simulación ----------
def perfil(usuario: Usuario) -> dict:
    ev = motor.evaluar(usuario)
    t = ev.tarifa
    return {
        "categoria": ev.categoria, "puntaje": ev.puntaje, "moneda": ev.moneda, "limite": n(ev.limite),
        "producto": ev.producto, "factores": ev.factores, "como_mejorar": ev.como_mejorar,
        "motivo": {"codigo": ev.motivo, "mensaje": ev.motivo_texto} if ev.motivo else None,
        "cuota_maxima": n(ev.cuota_maxima),
        "tarifa": None if t is None else {
            "tna": n(t.tna), "comision_otorgamiento": n(t.comision_otorgamiento), "seguro_mensual": n(t.seguro_mensual),
            "monto_min": n(t.monto_min), "plazo_min_meses": t.plazo_min_meses, "plazo_max_meses": t.plazo_max_meses,
            "garantia": n(t.garantia)},
        "garantia_disponible": n(ev.garantia_disponible),
    }


def _validar(ev: motor.Evaluacion, monto: Decimal, plazo: int, inicio: date) -> dict:
    if ev.limite == 0:
        codigo = ev.motivo if ev.motivo in ("mora_vigente", "sin_capacidad_pago") else "supera_limite"
        raise _error(codigo, ev.motivo_texto, {"limite": 0, "motivo": ev.motivo})
    t = ev.tarifa
    if not t.plazo_min_meses <= plazo <= t.plazo_max_meses:
        raise ValidationError({"plazo_meses": [f"El plazo va de {t.plazo_min_meses} a {t.plazo_max_meses} meses."]})
    if monto < t.monto_min:
        raise ValidationError({"monto": [f"El monto mínimo es {q2(t.monto_min)} {ev.moneda}."]})
    if monto > ev.limite:
        raise _error("supera_limite", f"Tu límite es {ev.limite} {ev.moneda}.", {"limite": n(ev.limite)})
    c = condiciones(monto, plazo, t, ev.parametro, inicio)
    if c["cuota"] > ev.cuota_maxima:
        raise _error("sin_capacidad_pago", "La cuota supera el 30 % de tus ingresos. Prueba con más plazo o menos monto.",
                     {"cuota": n(c["cuota"]), "cuota_maxima": n(ev.cuota_maxima)})
    tope = ev.parametro.tope_tea
    if tope is not None and c["costo_tope"] > tope:
        raise _error("tope_tasa_pais", "Estas condiciones superan la tasa máxima permitida en tu país.",
                     {"tope_tea": n(tope)})
    return c


def _fila_json(f: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, date) else str(v) if isinstance(v, Decimal) else v) for k, v in f.items()}


def _condiciones_dict(c: dict, moneda: str, producto: str) -> dict:
    return {
        "producto": producto, "moneda": moneda, "monto": n(c["monto"]), "plazo_meses": c["plazo_meses"],
        "tna": n(c["tna"]), "tea": n(c["tea"]), "cft": n(c["cft"]), "cuota": n(c["cuota"]),
        "total_a_pagar": n(c["total_a_pagar"]), "otorgamiento": n(c["otorgamiento"]),
        "impuestos": n(c["impuestos"]), "monto_neto": n(c["monto_neto"]),
        "cronograma": [{**{k: n(v) for k, v in f.items() if isinstance(v, Decimal)}, "numero": f["numero"],
                        "vencimiento": f["vencimiento"].isoformat()} for f in c["cronograma"]],
    }


def simular(usuario: Usuario, monto: Decimal, plazo: int) -> dict:
    ev = motor.evaluar(usuario)
    c = _validar(ev, q2(monto), plazo, hoy())
    return _condiciones_dict(c, ev.moneda, ev.producto)


# ---------- Oferta firme ----------
def oferta_dict(o: OfertaCredito) -> dict:
    cronograma = [{k: (v if k in ("numero", "vencimiento") else n(v)) for k, v in f.items()} for f in o.cronograma]
    return {
        "id": str(o.id), "estado": o.estado, "vence_en": o.vence_en, "producto": o.producto, "moneda": o.moneda_id,
        "monto": n(o.monto), "plazo_meses": o.plazo_meses, "tna": n(o.tna), "tea": n(o.tea), "cft": n(o.cft),
        "cuota": n(o.cuota), "total_a_pagar": n(o.total_a_pagar), "otorgamiento": n(o.otorgamiento),
        "impuestos": n(o.impuestos), "monto_neto": n(o.monto_neto), "cronograma": cronograma,
    }


def crear_oferta(usuario: Usuario, monto: Decimal, plazo: int, clave: str) -> dict:
    monto = q2(monto)
    previa = OfertaCredito.objects.filter(usuario=usuario, clave_idempotencia=clave).first()
    if previa:
        if previa.monto != monto or previa.plazo_meses != plazo:
            raise clave_repetida()
        return oferta_dict(previa)
    ev = motor.evaluar(usuario)
    ahora = timezone.now()
    c = _validar(ev, monto, plazo, ahora.date())
    with transaction.atomic():
        evaluacion = EvaluacionCredito.objects.create(
            usuario=usuario, puntaje=ev.puntaje, categoria=ev.categoria, factores=ev.factores, moneda_id=ev.moneda,
            ingreso_considerado=q6(ev.ingreso_considerado), cuota_maxima=q6(ev.cuota_maxima), limite=q6(ev.limite),
            producto=ev.producto, version_reglas=motor.VERSION, creada_en=ahora)
        oferta = OfertaCredito.objects.create(
            evaluacion=evaluacion, usuario=usuario, producto=ev.producto, moneda_id=ev.moneda, monto=monto,
            plazo_meses=plazo, tna=c["tna"], tea=c["tea"], cft=c["cft"], cuota=c["cuota"],
            total_a_pagar=c["total_a_pagar"], otorgamiento=c["otorgamiento"], impuestos=c["impuestos"],
            monto_neto=c["monto_neto"], cronograma=[_fila_json(f) for f in c["cronograma"]],
            vence_en=ahora + VIGENCIA_OFERTA, clave_idempotencia=clave, creada_en=ahora)
    return oferta_dict(oferta)


# ---------- Aceptar: desembolso ----------
def _saldos(usuario: Usuario) -> dict:
    return {c.moneda_id: n(c.saldo) for c in usuario.cuentas.filter(tipo="principal").order_by("moneda")}


def _usd(monto: Decimal, moneda: str) -> Decimal:
    return q6(motor.convertir(monto, moneda, "USD"))


def _op_previa(usuario: Usuario, clave: str) -> Operacion | None:
    return Operacion.objects.filter(usuario=usuario, clave_idempotencia=clave).first()


def _resultado_aceptar(credito: Credito) -> dict:
    return {"credito_id": str(credito.id), "operacion_id": str(credito.operacion_desembolso_id),
            "monto_neto": n(credito.oferta.monto_neto), "monto_garantia": n(credito.monto_garantia),
            "saldos": _saldos(credito.usuario)}


def aceptar(usuario: Usuario, oferta: OfertaCredito, clave: str) -> dict:
    with transaction.atomic():
        oferta = OfertaCredito.objects.select_for_update().get(pk=oferta.pk)
        existente = Credito.objects.filter(oferta=oferta).select_related("operacion_desembolso", "oferta").first()
        if existente:
            if existente.operacion_desembolso.clave_idempotencia != clave:
                raise estado_invalido("Esta oferta ya fue aceptada.")
            return _resultado_aceptar(existente)
        if _op_previa(usuario, clave):
            raise clave_repetida()
        ahora = timezone.now()
        if oferta.estado == "ofrecida" and oferta.vence_en < ahora:
            OfertaCredito.objects.filter(pk=oferta.pk).update(estado="vencida")
            oferta.estado = "vencida"
        if oferta.estado == "vencida":
            raise _error("oferta_vencida", "La oferta venció. Pide una nueva: las condiciones pueden cambiar.")
        if oferta.estado != "ofrecida":
            raise estado_invalido("La oferta no está disponible.")
        if motor.en_mora(usuario, ahora.date()):
            raise _error("mora_vigente", "Tienes una cuota vencida sin pagar.")

        moneda, cuenta = oferta.moneda_id, usuario.cuenta(oferta.moneda_id)
        garantia = cuenta_garantia = None
        if oferta.producto == "constructor":
            fraccion = motor.tarifa_vigente("constructor", "D", "USD").garantia
            garantia = (oferta.monto / fraccion).quantize(Q2, rounding=ROUND_CEILING)
            if cuenta.saldo < garantia:
                raise SaldoInsuficiente("Tu ahorro en dólares ya no alcanza para la garantía.",
                                        detalles={"garantia": n(garantia), "saldo": n(cuenta.saldo)})
            cuenta_garantia = usuario.cuenta("USD", "ahorro")

        op = Operacion.objects.create(
            id=uuid.uuid4(), usuario=usuario, tipo="desembolso", estado="completada", monto_origen=oferta.monto,
            moneda_origen_id=moneda, monto_destino=oferta.monto_neto, moneda_destino_id=moneda,
            monto_usd=_usd(oferta.monto, moneda), comision_usd=_usd(oferta.otorgamiento + oferta.impuestos, moneda),
            categoria_id="credito", descripcion=f"Desembolso de crédito {oferta.producto}",
            clave_idempotencia=clave, fecha=ahora, completada_en=ahora)
        asentar(op, cuenta, oferta.monto_neto - (garantia or 0))
        if garantia:
            asentar(op, cuenta_garantia, garantia)

        credito = Credito.objects.create(
            usuario=usuario, oferta=oferta, producto=oferta.producto, moneda_id=moneda, monto=oferta.monto,
            plazo_meses=oferta.plazo_meses, tna=oferta.tna, tea=oferta.tea, cft=oferta.cft, cuota=oferta.cuota,
            saldo_capital=oferta.monto, operacion_desembolso=op, cuenta_garantia=cuenta_garantia,
            monto_garantia=garantia, otorgado_en=ahora)
        # El cronograma de la oferta, con los vencimientos contados desde hoy
        Cuota.objects.bulk_create([Cuota(
            credito=credito, numero=f["numero"], vencimiento=sumar_meses(ahora.date(), f["numero"]),
            capital=D(f["capital"]), interes=D(f["interes"]), iva=D(f["iva"]), seguro=D(f["seguro"]))
            for f in oferta.cronograma])
        OfertaCredito.objects.filter(pk=oferta.pk).update(estado="aceptada")
    credito.refresh_from_db()
    return _resultado_aceptar(credito)


# ---------- Estado, mora y detalle ----------
def actualizar_estado(credito: Credito, dia: date | None = None) -> Credito:
    """Marca las cuotas vencidas y el estado del crédito (lo hará también el cierre diario, fase C5)."""
    if credito.estado not in ACTIVOS:
        return credito
    dia = dia or hoy()
    Cuota.objects.filter(credito=credito, estado="pendiente", vencimiento__lt=dia).update(estado="vencida")
    estado = "en_mora" if Cuota.objects.filter(credito=credito, estado="vencida").exists() else "vigente"
    if estado != credito.estado:
        Credito.objects.filter(pk=credito.pk).update(estado=estado, actualizado_en=timezone.now())
        credito.estado = estado
    return credito


def _parametro(credito: Credito) -> ParametroPaisCredito:
    return ParametroPaisCredito.objects.get(pais_id=credito.usuario.pais_residencia_id)


def punitorio_a_hoy(cuota: Cuota, credito: Credito, factor: Decimal, dia: date) -> Decimal:
    if cuota.estado == "pagada":
        return cuota.punitorio
    return max(cuota.punitorio, punitorio(cuota.capital, credito.tna, factor, (dia - cuota.vencimiento).days))


def _tramo(dias: int) -> str | None:
    return None if dias <= 0 else "1-30" if dias <= 30 else "31-60" if dias <= 60 else "61-90" if dias <= 90 else "90+"


def _plan_total(credito: Credito, cuotas: list[Cuota], factor: Decimal, dia: date) -> list[tuple[Cuota, dict]]:
    """Precancelación sin penalidad: lo vencido completo, la cuota en curso con el interés de los días
    transcurridos y del resto solo el capital."""
    plan, en_curso = [], True
    for c in cuotas:
        if c.estado == "vencida":
            plan.append((c, {"punitorio": punitorio_a_hoy(c, credito, factor, dia), "interes": c.interes,
                             "iva": c.iva, "seguro": c.seguro, "capital": c.capital}))
        elif en_curso:
            en_curso = False
            inicio = sumar_meses(credito.otorgado_en.date(), c.numero - 1) if c.numero > 1 else credito.otorgado_en.date()
            dias = max(0, min((dia - inicio).days, (c.vencimiento - inicio).days))
            fraccion = D(dias) / D(max(1, (c.vencimiento - inicio).days))
            plan.append((c, {"punitorio": D(0), "interes": q2(c.interes * fraccion), "iva": q2(c.iva * fraccion),
                             "seguro": q2(c.seguro * fraccion), "capital": c.capital}))
        else:
            plan.append((c, {"punitorio": D(0), "interes": D(0), "iva": D(0), "seguro": D(0), "capital": c.capital}))
    return plan


def detalle(credito: Credito) -> dict:
    actualizar_estado(credito)
    dia = hoy()
    factor = _parametro(credito).factor_punitorio
    cuotas = list(credito.cuotas.order_by("numero"))
    filas, vencido, punitorio_total = [], D(0), D(0)
    for c in cuotas:
        p = punitorio_a_hoy(c, credito, factor, dia)
        dias = (dia - c.vencimiento).days if c.estado == "vencida" else 0
        if c.estado == "vencida":
            vencido += c.capital + c.interes + c.iva + c.seguro + p
            punitorio_total += p
        filas.append({"numero": c.numero, "vencimiento": c.vencimiento.isoformat(), "capital": n(c.capital),
                      "interes": n(c.interes), "iva": n(c.iva), "seguro": n(c.seguro), "punitorio": n(p),
                      "total": n(c.capital + c.interes + c.iva + c.seguro + p), "pagado": n(c.pagado),
                      "estado": c.estado, "dias_atraso": dias, "pagada_en": c.pagada_en})
    activo = credito.estado in ACTIVOS
    pendientes = [c for c in cuotas if c.estado != "pagada"]
    proxima = next((f for f in filas if f["estado"] != "pagada"), None) if activo else None
    dias_atraso = max((f["dias_atraso"] for f in filas), default=0)
    parametro = _parametro(credito)
    return {
        "id": str(credito.id), "producto": credito.producto, "moneda": credito.moneda_id, "monto": n(credito.monto),
        "plazo_meses": credito.plazo_meses, "tna": n(credito.tna), "tea": n(credito.tea), "cft": n(credito.cft),
        "cuota": n(credito.cuota), "saldo_capital": n(credito.saldo_capital), "estado": credito.estado,
        "debito_automatico": credito.debito_automatico, "otorgado_en": credito.otorgado_en,
        "cancelado_en": credito.cancelado_en, "monto_garantia": n(credito.monto_garantia),
        "arrepentimiento_hasta": credito.otorgado_en + timedelta(days=parametro.dias_arrepentimiento)
        if parametro.dias_arrepentimiento else None,
        "deuda_vencida": n(vencido), "punitorio_a_hoy": n(punitorio_total), "dias_atraso": dias_atraso,
        "tramo_mora": _tramo(dias_atraso),
        "total_para_cancelar": n(sum((sum(p.values(), D(0)) for _, p in _plan_total(credito, pendientes, factor, dia)),
                                     D(0))) if activo else n(0),
        "proxima_cuota": proxima, "cuotas": filas,
    }


# ---------- Pagos ----------
def _resultado_pago(pago: PagoCredito) -> dict:
    credito = Credito.objects.get(pk=pago.credito_id)
    return {"operacion_id": str(pago.operacion_id), "monto": n(pago.monto),
            "imputacion": {k: (n(v) if k not in ("cuotas", "tipo") else v) for k, v in pago.imputacion.items()},
            "saldo_capital": n(credito.saldo_capital), "estado": credito.estado, "saldos": _saldos(credito.usuario)}


def _registrar_pago(credito: Credito, total: Decimal, imputacion: dict, clave: str, descripcion: str,
                    cierra: bool) -> PagoCredito:
    ahora = timezone.now()
    usuario, moneda = credito.usuario, credito.moneda_id
    op = Operacion.objects.create(
        id=uuid.uuid4(), usuario=usuario, tipo="pago_credito", estado="completada", monto_origen=total,
        moneda_origen_id=moneda, monto_usd=_usd(total, moneda), comision_usd=D(0), categoria_id="credito",
        descripcion=descripcion[:200], clave_idempotencia=clave, fecha=ahora, completada_en=ahora)
    liberada = credito.monto_garantia if cierra and credito.cuenta_garantia_id else D(0)
    asentar(op, usuario.cuenta(moneda), -total + liberada)   # al cancelar, la garantía vuelve a la cuenta
    if liberada:
        asentar(op, credito.cuenta_garantia, -liberada)
        imputacion["garantia_liberada"] = str(liberada)
    return PagoCredito.objects.create(operacion=op, credito=credito, monto=total, imputacion=imputacion, creado_en=ahora)


def _previo(usuario: Usuario, credito: Credito, clave: str, tipo: str, monto: Decimal | None) -> dict | None:
    op = _op_previa(usuario, clave)
    if op is None:
        return None
    pago = PagoCredito.objects.filter(operacion=op).first()
    if pago is None or pago.credito_id != credito.id or pago.imputacion.get("tipo") != tipo or (
            tipo == "adelanto" and D(pago.imputacion.get("solicitado", "0")) != monto):
        raise clave_repetida()
    return _resultado_pago(pago)


def _sumar(plan: list[tuple[Cuota, dict]]) -> dict:
    tot = {k: D(0) for k in ("punitorio", "interes", "iva", "seguro", "capital")}
    for _, partes in plan:
        for k in tot:
            tot[k] += partes[k]
    return tot


def _saldar(plan: list[tuple[Cuota, dict]], ahora: datetime) -> None:
    for c, p in plan:
        Cuota.objects.filter(pk=c.pk).update(
            punitorio=p["punitorio"], interes=p["interes"], iva=p["iva"], seguro=p["seguro"], capital=p["capital"],
            pagado=sum(p.values(), D(0)), estado="pagada", pagada_en=ahora)


def pagar(usuario: Usuario, credito: Credito, tipo: str, monto: Decimal | None, clave: str) -> dict:
    monto = q2(monto) if monto is not None else None
    with transaction.atomic():
        credito = Credito.objects.select_for_update().select_related("usuario").get(pk=credito.pk)
        previo = _previo(usuario, credito, clave, tipo, monto)
        if previo:
            return previo
        if credito.estado not in ACTIVOS:
            raise estado_invalido("Este crédito ya está cerrado.")
        dia, ahora = hoy(), timezone.now()
        actualizar_estado(credito, dia)
        factor = _parametro(credito).factor_punitorio
        pendientes = list(credito.cuotas.exclude(estado="pagada").order_by("numero"))
        vencidas = [c for c in pendientes if c.estado == "vencida"]

        if tipo == "cuota":
            c = pendientes[0]
            plan = [(c, {"punitorio": punitorio_a_hoy(c, credito, factor, dia), "interes": c.interes, "iva": c.iva,
                         "seguro": c.seguro, "capital": c.capital})]
            descripcion = f"Pago de cuota {c.numero} de {credito.plazo_meses}"
        elif tipo == "total":
            plan = _plan_total(credito, pendientes, factor, dia)
            descripcion = "Cancelación total del crédito"
        else:  # adelanto: primero lo vencido, el resto a capital; las cuotas que quedan se recalculan
            plan = [(c, {"punitorio": punitorio_a_hoy(c, credito, factor, dia), "interes": c.interes, "iva": c.iva,
                         "seguro": c.seguro, "capital": c.capital}) for c in vencidas]
            vencido = sum((sum(p.values(), D(0)) for _, p in plan), D(0))
            futuras = [c for c in pendientes if c.estado != "vencida"]
            capital_futuro = sum((c.capital for c in futuras), D(0))
            extra = monto - vencido
            if extra <= 0:
                raise ValidationError({"monto": [f"Primero hay que cubrir lo vencido: {vencido} {credito.moneda_id}."]})
            if extra >= capital_futuro:
                raise ValidationError({"monto": ["Con ese monto cancelas el crédito: usa la cancelación total."]})
            descripcion = "Adelanto de capital"

        totales = _sumar(plan)
        if tipo == "adelanto":
            totales["capital"] += extra
        total = sum(totales.values(), D(0))
        imputacion = {**{k: str(v) for k, v in totales.items()}, "cuotas": [c.numero for c, _ in plan], "tipo": tipo}
        if tipo == "adelanto":
            imputacion["solicitado"] = str(monto)
        saldo = credito.saldo_capital - totales["capital"]
        cierra = saldo == 0
        pago = _registrar_pago(credito, total, imputacion, clave, descripcion, cierra)
        _saldar(plan, ahora)
        if tipo == "adelanto":
            _recalcular(credito, futuras, capital_futuro - extra)
        quedan_vencidas = Cuota.objects.filter(credito=credito, estado="vencida").exists()
        Credito.objects.filter(pk=credito.pk).update(
            saldo_capital=saldo, estado="cancelado" if cierra else "en_mora" if quedan_vencidas else "vigente",
            cancelado_en=ahora if cierra else None, actualizado_en=ahora)
    return _resultado_pago(pago)


def _recalcular(credito: Credito, futuras: list[Cuota], saldo: Decimal) -> None:
    """Después de un adelanto: mismo plazo y tasa, cuotas más bajas (sistema francés sobre el saldo nuevo)."""
    parametro = _parametro(credito)
    categoria = credito.oferta.evaluacion.categoria if credito.producto == "personal" else "D"
    tarifa = motor.tarifa_vigente(credito.producto, categoria, credito.moneda_id)
    seguro = tarifa.seguro_mensual if tarifa else D(0)
    filas = cronograma_frances(saldo, credito.tna, len(futuras), seguro, parametro.iva_interes, hoy())
    for c, f in zip(futuras, filas):
        Cuota.objects.filter(pk=c.pk).update(capital=f["capital"], interes=f["interes"], iva=f["iva"], seguro=f["seguro"])
    Credito.objects.filter(pk=credito.pk).update(cuota=filas[0]["total"])


# ---------- Arrepentimiento ----------
def arrepentimiento(usuario: Usuario, credito: Credito, clave: str) -> dict:
    with transaction.atomic():
        credito = Credito.objects.select_for_update().select_related("usuario", "oferta").get(pk=credito.pk)
        previo = _previo(usuario, credito, clave, "arrepentimiento", None)
        if previo:
            return previo
        parametro = _parametro(credito)
        if credito.estado not in ACTIVOS or credito.cuotas.filter(estado="pagada").exists():
            raise estado_invalido("El arrepentimiento solo aplica a un crédito sin pagos.")
        if timezone.now() > credito.otorgado_en + timedelta(days=parametro.dias_arrepentimiento):
            raise _error("fuera_de_plazo", f"El plazo para arrepentirte es de {parametro.dias_arrepentimiento} días "
                                           "desde el desembolso.", {"dias": parametro.dias_arrepentimiento})
        # Devuelve el capital recibido sin intereses; la comisión de otorgamiento no se cobra.
        # Los impuestos al desembolso ya pagados no se recuperan.
        devolver = credito.monto - credito.oferta.otorgamiento
        imputacion = {"punitorio": "0", "interes": "0", "iva": "0", "seguro": "0", "capital": str(devolver),
                      "otorgamiento_devuelto": str(credito.oferta.otorgamiento), "cuotas": [], "tipo": "arrepentimiento"}
        pago = _registrar_pago(credito, devolver, imputacion, clave, "Arrepentimiento del crédito", True)
        ahora = timezone.now()
        Credito.objects.filter(pk=credito.pk).update(saldo_capital=0, estado="arrepentido", cancelado_en=ahora,
                                                     actualizado_en=ahora)
    return _resultado_pago(pago)


def cambiar_debito(credito: Credito, activo: bool) -> dict:
    if credito.estado not in ACTIVOS:
        raise estado_invalido("Este crédito ya está cerrado.")
    Credito.objects.filter(pk=credito.pk).update(debito_automatico=activo, actualizado_en=timezone.now())
    credito.debito_automatico = activo
    return detalle(credito)
