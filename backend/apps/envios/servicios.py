"""Casos de uso de envíos sobre el modelo de datos: evaluar, confirmar, esperar y cancelar.

Tablas: destinatario, dispositivo, operacion (tipo envio), asiento y evaluacion_riesgo (esquema mandale).
- Evaluar no mueve plata: crea la operación en estado `pendiente` (o `pausada` con `disponible_desde` si el
  riesgo es alto) y su evaluación de riesgo. La operación guarda la cotización (montos, tasa, comisión, ruta).
- Confirmar recalcula en el servidor: vigencia de la cotización, fricción según riesgo y saldo. El débito
  (asiento) y la liquidación del proveedor van en una sola transacción.
- Idempotencia: (usuario, clave_idempotencia) es único; un doble toque devuelve la misma operación.
"""
from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, Decimal
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.cuentas.errores import ErrorNegocio
from apps.cuentas.models import Destinatario, Dispositivo, Usuario
from apps.operaciones.models import Operacion
from apps.operaciones.servicios import asentar
from apps.proveedor.integraciones.bancos import banco_por_clave
from apps.proveedor.integraciones.feriados import sumar_dias_habiles
from apps.proveedor.sandbox import proveedor
from apps.proveedor.tasas import obtener_tasa
from apps.proveedor.titulares import buscar_en_registro, buscar_titular, estado_red
from apps.riesgo import perfil as perfil_riesgo
from apps.riesgo.models import EvaluacionRiesgo
from apps.riesgo.reglas import PROPOSITOS, VERSION_REGLAS, Evaluacion, Perfil, detectar_patrones, evaluar as evaluar_riesgo
from apps.telegram import avisos

from .dominio.cotizacion import MARGEN_QR, SPREAD_BANCO, Ruta, Tasa, cotizar, q
from .dominio.destinatario import Verificacion, es_solo_vinculo, palabras, verificar
from .dominio.paises import PAISES
from .dominio.validadores import METODO_POR_TIPO, TIPOS_CON_VERIFICADOR

VIGENCIA = timedelta(seconds=120)
TOLERANCIA_COTIZACION = Decimal("0.005")
PROPOSITOS_RIESGOSOS = {"inversion", "pedido_por_mensaje"}
RELACION_POR_PALABRA = {
    "mama": "familia", "mami": "familia", "madre": "familia", "papa": "familia", "padre": "familia", "hijo": "familia",
    "hija": "familia", "hermano": "familia", "hermana": "familia", "abuela": "familia", "abuelo": "familia",
    "tia": "familia", "tio": "familia", "esposo": "familia", "esposa": "familia", "amigo": "amigo", "amiga": "amigo",
}


# ---------- Errores de negocio (formato {"error", "mensaje"} vía apps.cuentas.errores) ----------
class EnvioBloqueado(ErrorNegocio):
    default_code = "envio_bloqueado"
    default_detail = "Este envío tiene un bloqueo que hay que resolver primero."


class CotizacionCambio(ErrorNegocio):
    default_code = "cotizacion_cambio"
    default_detail = "La cotización cambió. Revisa los nuevos montos y confirma de nuevo."


class ConfirmacionRequerida(ErrorNegocio):
    status_code = 428
    default_code = "confirmacion_requerida"
    default_detail = "Falta confirmar el envío."


class EstadoInvalido(ErrorNegocio):
    default_code = "estado_invalido"
    default_detail = "Este envío ya no se puede modificar."


class EnvioFallido(ErrorNegocio):
    status_code = 502
    default_code = "envio_fallido"
    default_detail = "El envío no se pudo completar. No se movió tu plata."


# ---------- Pedido y análisis ----------
@dataclass
class Pedido:
    monto: Decimal
    moneda: str
    pais: str
    clave: str
    nombre: str = ""
    preferencia: str = "equilibrado"
    ruta: str | None = None  # si la persona eligió una ruta distinta de la recomendada
    texto_pedido: str = ""
    mensaje_contexto: str = ""  # mensaje que recibió pidiéndole la plata (no se guarda)
    mensaje: str = ""  # mensaje para el destinatario (operacion.mensaje)
    huella: str = ""  # identificador del navegador; se guarda solo su SHA-256
    comportamiento: dict = field(default_factory=dict)
    clave_idempotencia: str = ""


@dataclass
class Analisis:
    pedido: Pedido
    verificacion: Verificacion
    tasa: Tasa
    rutas: list[Ruta]
    recomendada: str | None
    elegida: str | None
    riesgo: Evaluacion
    perfil: Perfil
    destinatario: Destinatario | None
    bloqueos: list[dict]
    ahorro_usd: Decimal
    saldo_usd: Decimal

    def ruta(self) -> Ruta | None:
        return next((r for r in self.rutas if r.id == self.elegida), None)

    def a_dict(self) -> dict:
        v, val, t, p = self.verificacion, self.verificacion.validacion, self.tasa, self.pedido
        return {
            "pedido": {"monto": str(p.monto), "moneda": p.moneda, "pais": p.pais, "nombre": p.nombre, "preferencia": p.preferencia},
            "pais": {"codigo": p.pais, **PAISES[p.pais]},
            "destinatario": {
                "valida": val.valida, "tipo": val.tipo, "motivo": val.motivo,
                "enmascarado": enmascarar(val.normalizada) if val.valida else None,
                "metodo": METODO_POR_TIPO.get(val.tipo) if val.valida else None,
                "verificador": val.tipo in TIPOS_CON_VERIFICADOR, "solo_estructura": val.solo_estructura,
                "titular": v.titular.nombre if v.titular else None,
                "institucion": v.titular.institucion if v.titular else None,
                "banco": banco_por_clave(p.pais, val.tipo, val.normalizada) if val.valida else None,
                "coincidencia_nombre": v.coincidencia_nombre, "sugerencia": v.sugerencia,
                "guardado": {"id": str(self.destinatario.id), "nombre": self.destinatario.nombre} if self.destinatario else None,
                "avisos": [{"codigo": a.codigo, "severidad": a.severidad, "texto": a.texto} for a in v.avisos],
            },
            "tasa": {
                "moneda": t.moneda, "referencia": str(t.referencia), "conversion": str(t.conversion), "fuente": t.fuente,
                "actualizada": t.actualizada.isoformat() if t.actualizada else None, "en_vivo": t.en_vivo,
            },
            "rutas": [r.a_dict() for r in self.rutas],
            "recomendada": self.recomendada,
            "elegida": self.elegida,
            "ahorro_usd": str(self.ahorro_usd),
            "riesgo": self.riesgo.a_dict(),
            "bloqueos": self.bloqueos,
            "puede_enviar": not self.bloqueos,
            "saldo_usd": str(self.saldo_usd),
        }


def hash_identificador(normalizado: str) -> str:
    """Igual que ml/generar_datos.py: SHA-256 del identificador normalizado."""
    return hashlib.sha256(normalizado.encode()).hexdigest()


def enmascarar(normalizado: str | None) -> str | None:
    return f"•••• {normalizado[-4:]}" if normalizado else None


def hora_brasil(ahora: datetime | None = None) -> int:
    return (ahora or timezone.now()).astimezone(ZoneInfo("America/Sao_Paulo")).hour


DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


def eta_banco(pais: str) -> str:
    """Transferencia bancaria: 3 días hábiles con los feriados del país destino (Nager.Date)."""
    hoy = timezone.now().astimezone(ZoneInfo(PAISES[pais]["zona"])).date()
    llega = sumar_dias_habiles(pais, hoy, 3)
    return f"3 días hábiles: llega el {DIAS[llega.weekday()]} {llega:%d/%m}"


def _destinatario_guardado(usuario: Usuario, pais: str, normalizado: str | None) -> Destinatario | None:
    if not normalizado:
        return None
    return (Destinatario.objects.filter(usuario=usuario, pais_id=pais, identificador_hash=hash_identificador(normalizado))
            .exclude(estado="bloqueado").order_by("fecha_alta").first())


def analizar(usuario: Usuario, pedido: Pedido, senal_ia: dict | None = None) -> Analisis:
    p = PAISES[pedido.pais]
    verif = verificar(pedido.pais, pedido.clave, pedido.nombre, buscar_titular, buscar_en_registro)
    tasa = obtener_tasa(p["moneda"])
    rutas, rec_id = cotizar(
        monto=pedido.monto, moneda=pedido.moneda, pais=pedido.pais, verificacion=verif, tasa=tasa,
        estado_red=estado_red(pedido.pais), hora_brasil=hora_brasil(), preferencia=pedido.preferencia,
        eta_banco=eta_banco(pedido.pais),
    )
    elegida = pedido.ruta if any(r.id == pedido.ruta and r.disponible for r in rutas) else rec_id
    ruta = next((r for r in rutas if r.id == elegida), None) or rutas[0]

    guardado = _destinatario_guardado(usuario, pedido.pais, verif.validacion.normalizada)
    huella_hash = hashlib.sha256(pedido.huella.encode()).hexdigest() if pedido.huella else None
    perfil = perfil_riesgo.armar_perfil(usuario.id, guardado.id if guardado else None, guardado.fecha_alta if guardado else None, huella_hash)
    patrones = detectar_patrones(pedido.texto_pedido, pedido.mensaje_contexto)
    prob = perfil_riesgo.probabilidad_modelo({
        "monto_usd": ruta.monto_usd,
        "ratio_promedio": (ruta.monto_usd / perfil.promedio_usd) if perfil.promedio_usd else 0,
        "destinatario_nuevo": int(perfil.destinatario_nuevo),
        "pais_nuevo": int(perfil.n_envios > 0 and pedido.pais not in perfil.paises_conocidos),
        "nombre_no_coincide": int(verif.coincidencia_nombre == "no_coincide"),
        "patrones_estafa": len(patrones),
        "hora_utc": timezone.now().hour,
    })
    riesgo = evaluar_riesgo(
        texto_pedido=pedido.texto_pedido, mensaje_contexto=pedido.mensaje_contexto, verificacion=verif, pais=pedido.pais,
        monto_usd=ruta.monto_usd, perfil=perfil, comportamiento=pedido.comportamiento, senal_ia=senal_ia,
        probabilidad_modelo=prob,
    )

    bloqueos = [{"codigo": a.codigo, "texto": a.texto} for a in verif.avisos if a.severidad == "bloqueo"]
    if elegida is None:
        for r in rutas:
            for b in r.bloqueos:
                if all(x["codigo"] != b["codigo"] for x in bloqueos):
                    bloqueos.append(b)
        if not bloqueos:
            bloqueos.append({"codigo": "SIN_RUTA", "texto": "No hay una ruta disponible para este envío ahora."})
    if guardado and guardado.estado == "reportado":
        bloqueos.append({"codigo": "DESTINATARIO_REPORTADO", "texto": "Esta cuenta fue reportada como posible estafa."})

    saldo = usuario.cuenta("USD").saldo
    elegida_ruta = next((r for r in rutas if r.id == elegida), None)
    if elegida_ruta and elegida_ruta.total_usd > saldo:
        bloqueos.append({"codigo": "SALDO_INSUFICIENTE", "texto": f"Necesitas US$ {elegida_ruta.total_usd} y tienes US$ {q(saldo)}."})

    banco = next(r for r in rutas if r.id == "transferencia_bancaria")
    ahorro = max(Decimal("0"), banco.costo_usd - elegida_ruta.costo_usd) if elegida_ruta and elegida_ruta.id != banco.id else Decimal("0")
    return Analisis(pedido, verif, tasa, rutas, rec_id, elegida, riesgo, perfil, guardado, bloqueos, ahorro, saldo)


# ---------- Evaluar ----------
def _relacion(nombre: str) -> str | None:
    for w in palabras(nombre):
        if w in RELACION_POR_PALABRA:
            return RELACION_POR_PALABRA[w]
    return None


def _nombre_destinatario(pedido: Pedido, verif: Verificacion) -> str:
    if pedido.nombre:
        n = pedido.nombre.strip()
        return n[3:].strip().capitalize() if es_solo_vinculo(n) and n.lower().startswith("mi ") else n
    return verif.titular.nombre if verif.titular else "Destinatario"


def evaluar(usuario: Usuario, pedido: Pedido, senal_ia: dict | None = None) -> tuple[dict, Operacion | None]:
    """Devuelve (análisis, operación). La operación es None si hay bloqueos: no se registra nada."""
    if pedido.clave_idempotencia:
        previa = Operacion.objects.filter(usuario=usuario, clave_idempotencia=pedido.clave_idempotencia).first()
        if previa:  # doble toque o reintento
            return evaluacion_guardada(previa), previa

    a = analizar(usuario, pedido, senal_ia)
    if a.bloqueos:
        return a.a_dict(), None

    ruta, v = a.ruta(), a.verificacion.validacion
    ahora = timezone.now()
    alto = a.riesgo.nivel == "alto"
    with transaction.atomic():
        dest = a.destinatario or Destinatario.objects.create(
            usuario=usuario, nombre=_nombre_destinatario(pedido, a.verificacion)[:120], pais_id=pedido.pais,
            moneda_id=PAISES[pedido.pais]["moneda"], relacion=_relacion(pedido.nombre), metodo=METODO_POR_TIPO[v.tipo],
            identificador_enmascarado=enmascarar(v.normalizada), identificador_hash=hash_identificador(v.normalizada),
            fecha_alta=ahora,
        )
        disp = None
        if pedido.huella:
            huella_hash = hashlib.sha256(pedido.huella.encode()).hexdigest()
            disp, creado = Dispositivo.objects.get_or_create(usuario=usuario, huella_hash=huella_hash, defaults={"etiqueta": None})
            if not creado:
                Dispositivo.objects.filter(pk=disp.pk).update(ultimo_uso=ahora)
        op = Operacion.objects.create(
            usuario=usuario, tipo="envio", estado="pausada" if alto else "pendiente",
            monto_origen=ruta.monto_usd, moneda_origen_id="USD", monto_destino=ruta.recibe_monto,
            moneda_destino_id=ruta.recibe_moneda, monto_usd=ruta.monto_usd, tasa_aplicada=ruta.tasa_aplicada,
            comision_usd=ruta.comision_usd, ruta=ruta.id, destinatario=dest, categoria_id="envios",
            descripcion=f"{dest.nombre} · {PAISES[pedido.pais]['nombre']}"[:200], mensaje=(pedido.mensaje or None),
            dispositivo=disp, disponible_desde=ahora + timedelta(seconds=settings.PAUSA_RIESGO_ALTO_SEGUNDOS) if alto else None,
            clave_idempotencia=(pedido.clave_idempotencia or f"envio-{uuid.uuid4()}")[:64], fecha=ahora,
        )
        EvaluacionRiesgo.objects.create(
            operacion=op, puntaje=a.riesgo.puntaje, nivel=a.riesgo.nivel, reglas_cumplidas=a.riesgo.reglas,
            senales_texto=a.riesgo.senales, probabilidad_modelo=a.riesgo.probabilidad_modelo,
            version_reglas=VERSION_REGLAS, version_modelo=perfil_riesgo.version_modelo(),
            perfil_snapshot=a.perfil.a_dict(), senales_comportamiento=pedido.comportamiento or {},
        )
    op.refresh_from_db()  # montos como los guarda la base (NUMERIC(20,6)), igual que en las demás respuestas
    d = a.a_dict()
    d["destinatario"]["guardado"] = {"id": str(dest.id), "nombre": dest.nombre}
    return d, op


def evaluacion_guardada(op: Operacion) -> dict:
    """Resumen de una operación ya evaluada (para idempotencia y detalle)."""
    ev = op.evaluaciones.order_by("-creado_en").first()
    return {"riesgo": riesgo_dict(ev)} if ev else {}


def riesgo_dict(ev: EvaluacionRiesgo | None) -> dict | None:
    if ev is None:
        return None
    return {
        "puntaje": ev.puntaje, "nivel": ev.nivel, "reglas": ev.reglas_cumplidas, "senales": ev.senales_texto,
        "propositos": PROPOSITOS if ev.nivel == "medio" else [], "proposito": ev.proposito, "decision": ev.decision,
    }


# ---------- Confirmar ----------
def _recotizar(op: Operacion) -> tuple[Decimal, Decimal]:
    """Nueva tasa y monto en USD para entregar el mismo monto_destino (lo que se le prometió a quien recibe)."""
    t = obtener_tasa(op.moneda_destino_id)
    neta = t.conversion * (1 - MARGEN_QR) if op.ruta == "dolar_digital_qr" else t.referencia * (1 - SPREAD_BANCO)
    return q(neta, 6), q(op.monto_destino / neta, 2, ROUND_CEILING)


def confirmar(op: Operacion, proposito: str | None, confirmaciones: dict) -> Operacion:
    if op.tipo != "envio" or op.estado not in ("pendiente", "pausada"):
        raise EstadoInvalido()
    ev = op.evaluaciones.order_by("-creado_en").first()
    ahora = timezone.now()

    # Cotización: dentro de la vigencia se respeta; vencida, se recotiza y si cambió más de 0,5 % se vuelve a confirmar.
    if ahora > op.fecha + VIGENCIA:
        tasa, monto_usd = _recotizar(op)
        cambio = abs(monto_usd - op.monto_usd) / op.monto_usd
        Operacion.objects.filter(pk=op.pk).update(tasa_aplicada=tasa, monto_origen=monto_usd, monto_usd=monto_usd, fecha=ahora)
        op.refresh_from_db()
        if cambio > TOLERANCIA_COTIZACION:
            raise CotizacionCambio(extra={"monto_usd": str(op.monto_usd), "monto_destino": str(op.monto_destino), "tasa_aplicada": str(op.tasa_aplicada)})

    # Fricción proporcional al riesgo, exigida por el servidor.
    nivel = ev.nivel if ev else "bajo"
    if nivel == "medio" and op.estado == "pendiente":
        if proposito not in PROPOSITOS:
            raise ConfirmacionRequerida("Antes de enviar, cuéntanos para qué es esta plata.", extra={"propositos": PROPOSITOS})
        EvaluacionRiesgo.objects.filter(pk=ev.pk).update(proposito=proposito)
        if proposito in PROPOSITOS_RIESGOSOS:
            # Inversión o "me lo pidieron por mensaje": pasa a pausa de seguridad.
            hasta = ahora + timedelta(seconds=settings.PAUSA_RIESGO_ALTO_SEGUNDOS)
            Operacion.objects.filter(pk=op.pk).update(estado="pausada", disponible_desde=hasta)
            raise ConfirmacionRequerida(
                "Por seguridad, este envío queda en pausa unos segundos. Verifica con la persona por otro medio.",
                extra={"espera_segundos": settings.PAUSA_RIESGO_ALTO_SEGUNDOS},
            )
    if op.estado == "pausada":
        if not (confirmaciones.get("verifico_otro_canal") and confirmaciones.get("acepta_riesgo")):
            raise ConfirmacionRequerida("Envío en pausa de seguridad: confirma que verificaste por otro canal.")
        if ahora < op.disponible_desde:
            faltan = int((op.disponible_desde - ahora).total_seconds()) + 1
            raise ConfirmacionRequerida(f"Pausa de seguridad: podrás confirmar en {faltan} s.", extra={"espera_segundos": faltan})

    # Débito + liquidación en una sola transacción. Si el proveedor falla, no queda nada asentado.
    try:
        with transaction.atomic():
            bloqueada = Operacion.objects.select_for_update().get(pk=op.pk)
            if bloqueada.estado not in ("pendiente", "pausada"):
                raise EstadoInvalido()
            asentar(bloqueada, op.usuario.cuenta("USD"), -(bloqueada.monto_usd + bloqueada.comision_usd))
            resultado = proveedor().ejecutar(bloqueada)
            if not resultado.exito:
                raise EnvioFallido(resultado.detalle)
            bloqueada.estado, bloqueada.completada_en = "completada", timezone.now()
            bloqueada.save(update_fields=["estado", "completada_en"])
            if ev:
                EvaluacionRiesgo.objects.filter(pk=ev.pk).update(decision="confirmo")
            if bloqueada.dispositivo_id:
                Dispositivo.objects.filter(pk=bloqueada.dispositivo_id).update(confiable=True, ultimo_uso=bloqueada.completada_en)
            avisos.notificar_envio_entregado(bloqueada)
    except EnvioFallido:
        Operacion.objects.filter(pk=op.pk).update(estado="fallida")
        raise
    op.refresh_from_db()
    return op


def esperar(op: Operacion) -> Operacion:
    """La persona decide esperar antes de confirmar (decision = espero)."""
    if op.estado not in ("pendiente", "pausada"):
        raise EstadoInvalido()
    op.evaluaciones.update(decision="espero")
    return op


def cancelar(op: Operacion) -> Operacion:
    if op.estado not in ("pendiente", "pausada"):
        raise EstadoInvalido()
    Operacion.objects.filter(pk=op.pk).update(estado="cancelada")
    op.evaluaciones.update(decision="cancelo")
    op.refresh_from_db()
    return op
