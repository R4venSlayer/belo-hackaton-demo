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

from .dominio.cotizacion import BANCO_FIJO_USD, BANCO_SPREAD, Cotizacion, cotizar as cotizar_rutas, q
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


def cotizacion(destinatario: Destinatario, monto: Decimal, modo: str) -> tuple[Cotizacion, str, object]:
    pais = destinatario.pais_id
    tasa = obtener_tasa(destinatario.moneda_id)
    texto, fecha = llega_bancaria(pais)
    # M2: origen USD (tasa 1); M3 agrega moneda_origen. La tasa de destino es la de mercado, sin márgenes
    # previos: el único margen lo aplica cotizar (MARGEN_CAMBIO).
    cot = cotizar_rutas(monto=monto, modo=modo, pais=pais, tasa_origen=Decimal("1"), tasa_destino=tasa.referencia,
                        moneda_origen="USD", estado_red=estado_red(pais),
                        hora_brasil=hora_brasil(), llega_bancaria=texto)
    return cot, fecha, tasa


def plan_recarga(usuario: Usuario, necesario_usd: Decimal) -> dict:
    """Recarga desde la moneda local de la persona para cubrir monto + comisión (contrato §7.2)."""
    saldo = usuario.cuenta("USD").saldo
    falta = max(Decimal("0"), q(Decimal(necesario_usd) - saldo, 2, ROUND_CEILING))
    moneda = usuario.pais_residencia.moneda_local_id
    tasa = tasa_vigente(moneda)
    return {"necesaria": falta > 0, "usd": falta, "desde_moneda": moneda,
            "monto_local": q(falta * tasa, 2, ROUND_CEILING), "tasa": tasa}


def _recarga_dict(r: dict) -> dict:
    return {"necesaria": r["necesaria"], "usd": n(r["usd"]), "desde_moneda": r["desde_moneda"],
            "monto_local": n(r["monto_local"]), "tasa": n(r["tasa"])}


# ---------- §7.2 Cotizar ----------
def cotizar(usuario: Usuario, destinatario: Destinatario, monto: Decimal, modo: str) -> dict:
    cot, fecha_bancaria, tasa = cotizacion(destinatario, monto, modo)
    rec = cot.ruta(None) or cot.rutas[0]
    rutas = []
    for r in cot.rutas:
        d = {"ruta": r.ruta, "comision_usd": n(r.comision_usd), "monto_destino": n(r.monto_destino),
             "total_debitado_usd": n(cot.monto_usd + r.comision_usd),
             "llega_en": r.llega_en, "recomendada": r.recomendada}
        if not r.disponible:
            d["disponible"] = False
        if r.avisos:
            d["avisos"] = r.avisos
        if r.ruta == "transferencia_bancaria":
            d["llega_el"] = fecha_bancaria
        rutas.append(d)
    return {
        "monto_usd": n(cot.monto_usd), "moneda_destino": cot.moneda_destino, "tasa": n(cot.tasa),
        "rutas": rutas,
        "saldo_usd": n(usuario.cuenta("USD").saldo),
        "recarga": _recarga_dict(plan_recarga(usuario, cot.monto_usd + rec.comision_usd)),
        "referencia_banco_tradicional": {"costo_usd": n(cot.referencia_costo_usd), "llega_en": "2 a 3 días", "supuesto": True},
        "fuente_tasa": {"fuente": tasa.fuente, "en_vivo": tasa.en_vivo},
    }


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
    """Diferencia entre la referencia bancaria y la comisión que pagó la persona."""
    primera = op.evaluaciones.order_by("creado_en").first()
    banco = primera.perfil_snapshot.get("banco_costo_usd") if primera else None
    # Las operaciones de la semilla no tienen el snapshot; se usa la misma referencia
    # bancaria del producto (15 USD + 3 % del monto).
    referencia = Decimal(str(banco)) if banco is not None else BANCO_FIJO_USD + op.monto_usd * BANCO_SPREAD
    return max(Decimal("0"), referencia - op.comision_usd)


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
                    "ahorro_banco_usd": n(_ahorro_banco(op)) if _ahorro_banco(op) is not None else None},
        # La clave es la del envío: permite confirmar desde otro dispositivo sin registro local.
        "clave_idempotencia": op.clave_idempotencia,
    }
    if op.disponible_desde:
        d["disponible_desde"] = op.disponible_desde
    if op.completada_en:
        d["completada_en"] = op.completada_en
    return d


# ---------- §7.3 Evaluar ----------
@transaction.atomic
def evaluar(usuario: Usuario, *, destinatario_id, monto_usd: Decimal, ruta: str | None, recargar: bool, mensaje: str,
            senales: dict, clave_idempotencia: str, huella: str | None) -> tuple[dict, bool]:
    Usuario.objects.select_for_update().only("pk").get(pk=usuario.pk)
    solicitud = {"destinatario_id": str(destinatario_id), "monto_usd": str(monto_usd.normalize()),
                 "ruta": ruta, "recargar": recargar, "mensaje": mensaje,
                 "pego_cuenta": bool(senales.get("pego_cuenta")), "cambios_pestana": senales.get("cambios_pestana", 0)}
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

    cot, _, _ = cotizacion(dest, monto_usd, "envia")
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
            usuario=usuario, tipo="envio", estado="pendiente", monto_origen=cot.monto_usd, moneda_origen_id="USD",
            monto_destino=elegida.monto_destino, moneda_destino_id=cot.moneda_destino, monto_usd=cot.monto_usd,
            tasa_aplicada=cot.tasa, comision_usd=elegida.comision_usd, ruta=elegida.ruta, destinatario=dest,
            categoria_id="envios", descripcion=f"Envío a {dest.nombre}"[:200], mensaje=mensaje or None,
            dispositivo=disp, clave_idempotencia=clave_idempotencia, fecha=ahora,
        )
        recarga_usd = plan_recarga(usuario, cot.monto_usd + elegida.comision_usd)["usd"] if recargar else Decimal("0")
        _guardar_evaluacion(op, ev, perfil, {**comportamiento, "pego_identificador": pego},
                            contexto={"solicitud": solicitud, "recarga_usd": str(recarga_usd),
                                      "banco_costo_usd": str(cot.referencia_costo_usd)})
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
    cuenta_usd = usuario.cuenta("USD")
    total = op.monto_usd + op.comision_usd
    conversion = None
    if cuenta_usd.saldo < total:
        if not recargar:
            raise SaldoInsuficiente(detalles={"faltan_usd": n(q(total - cuenta_usd.saldo))})
        plan = plan_recarga(usuario, total)
        moneda = plan["desde_moneda"]
        if moneda == "USD" or usuario.cuenta(moneda).saldo < plan["monto_local"]:
            raise SaldoInsuficiente("Tampoco alcanza el saldo en tu moneda local para recargar.",
                                    detalles={"faltan_usd": n(plan["usd"])})
        ahora = timezone.now()
        conversion = Operacion.objects.create(
            usuario=usuario, tipo="conversion", estado="completada", monto_origen=plan["monto_local"], moneda_origen_id=moneda,
            monto_destino=plan["usd"], moneda_destino_id="USD", monto_usd=plan["usd"], tasa_aplicada=plan["tasa"],
            categoria_id="conversiones", descripcion=f"Conversión {moneda} → USD", operacion_padre=op,
            dispositivo_id=op.dispositivo_id, clave_idempotencia=f"recarga-{op.id}"[:64], fecha=ahora, completada_en=ahora,
        )
        asentar(conversion, usuario.cuenta(moneda), -plan["monto_local"])
        asentar(conversion, cuenta_usd, plan["usd"])
    asentar(op, cuenta_usd, -total)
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
        hija = Operacion.objects.create(
            usuario=original.usuario, tipo="envio", estado="pendiente", monto_origen=monto_usd, moneda_origen_id="USD",
            monto_destino=q(monto_usd * original.tasa_aplicada, dec), moneda_destino_id=original.moneda_destino_id,
            monto_usd=monto_usd, tasa_aplicada=original.tasa_aplicada, comision_usd=original.comision_usd, ruta=original.ruta,
            destinatario=original.destinatario, categoria_id="envios", descripcion=original.descripcion,
            mensaje=original.mensaje, dispositivo_id=original.dispositivo_id, operacion_padre=original,
            clave_idempotencia=clave, fecha=ahora,
        )
        _ejecutar(hija, recargar=False)
        resto = original.monto_usd - monto_usd
        Operacion.objects.filter(pk=original.pk).update(
            monto_origen=resto, monto_usd=resto, monto_destino=q(resto * original.tasa_aplicada, dec), estado="pausada",
            disponible_desde=original.disponible_desde or ahora + timedelta(seconds=settings.PAUSA_RIESGO_ALTO_SEGUNDOS))
        EvaluacionRiesgo.objects.filter(pk=ev.pk).update(decision="envio_parcial")
    hija.refresh_from_db()
    op.refresh_from_db()
    return _resultado_parcial(hija, op)


def _resultado_parcial(hija: Operacion, resto: Operacion) -> dict:
    return {
        "parcial": {"operacion_id": str(hija.id), "estado": hija.estado, "monto_usd": n(hija.monto_usd)},
        "resto": {"operacion_id": str(resto.id), "estado": resto.estado, "monto_usd": n(resto.monto_usd),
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
