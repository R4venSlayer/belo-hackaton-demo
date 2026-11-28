"""Casos de uso de envíos: evaluar, ejecutar y cancelar.

Reglas que este módulo garantiza:
- El servidor recalcula destinatario, ruta y riesgo al ejecutar: nunca confía en lo que manda el cliente.
- La cotización mostrada se respeta mientras está vigente; si venció y cambió más de 0,5 %, se vuelve a pedir confirmación.
- La fricción depende del riesgo: medio = responder la pregunta; alto = verificación por otro canal + pausa de seguridad.
- Débito y ejecución son atómicos: si el proveedor falla, el saldo se devuelve con un movimiento de reverso.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone
from apps.cuentas.errores import ErrorNegocio
from apps.cuentas.models import Destinatario
from apps.gestion import libro
from apps.proveedor.integraciones.bancos import banco_por_clave
from apps.proveedor.integraciones.feriados import sumar_dias_habiles
from apps.proveedor.sandbox import proveedor
from apps.proveedor.tasas import obtener_tasa
from apps.proveedor.titulares import buscar_en_registro, buscar_titular, buscar_usuario, estado_red
from apps.riesgo import perfil
from apps.riesgo.reglas import Evaluacion, detectar_patrones, evaluar as evaluar_riesgo
from apps.telegram import avisos

from .dominio.cotizacion import Ruta, Tasa, cotizar
from .dominio.destinatario import Verificacion, verificar
from .dominio.paises import PAISES
from .dominio.validadores import TIPOS_CON_VERIFICADOR
from .models import Envio

VIGENCIA = timedelta(seconds=120)
PAUSA_RIESGO_ALTO = timedelta(seconds=30)
TOLERANCIA_COTIZACION = Decimal("0.005")


# ---------- Errores de negocio (formato {"error", "mensaje"} vía apps.cuentas.errores) ----------
class EnvioBloqueado(ErrorNegocio):
    status_code = 409
    default_code = "envio_bloqueado"
    default_detail = "Este envío tiene un bloqueo que hay que resolver primero."


class CotizacionCambio(ErrorNegocio):
    status_code = 409
    default_code = "cotizacion_cambio"
    default_detail = "La cotización cambió. Revisa los nuevos montos y confirma de nuevo."


class ConfirmacionRequerida(ErrorNegocio):
    status_code = 428
    default_code = "confirmacion_requerida"
    default_detail = "Falta confirmar el envío."


class EstadoInvalido(ErrorNegocio):
    status_code = 409
    default_code = "estado_invalido"
    default_detail = "Este envío ya no se puede modificar."


# ---------- Análisis ----------
@dataclass
class Pedido:
    monto: Decimal
    moneda: str
    pais: str
    clave: str
    nombre: str = ""
    preferencia: str = "equilibrado"
    texto_pedido: str = ""
    mensaje_contexto: str = ""

    @classmethod
    def de_envio(cls, e: Envio) -> "Pedido":
        return cls(e.monto, e.moneda, e.pais, e.clave_ingresada, e.nombre_indicado, e.preferencia, e.texto_pedido, e.mensaje_contexto)


@dataclass
class Analisis:
    pedido: Pedido
    verificacion: Verificacion
    tasa: Tasa
    rutas: list[Ruta]
    recomendada: str | None
    riesgo: Evaluacion
    bloqueos: list[dict]
    ahorro_usd: Decimal
    saldo_usd: Decimal

    def ruta(self, ruta_id: str | None) -> Ruta | None:
        return next((r for r in self.rutas if r.id == (ruta_id or self.recomendada)), None)

    def a_dict(self) -> dict:
        v, val = self.verificacion, self.verificacion.validacion
        t = self.tasa
        return {
            "pedido": {
                "monto": str(self.pedido.monto), "moneda": self.pedido.moneda, "pais": self.pedido.pais,
                "clave": self.pedido.clave, "nombre": self.pedido.nombre, "preferencia": self.pedido.preferencia,
            },
            "pais": {"codigo": self.pedido.pais, **PAISES[self.pedido.pais]},
            "destinatario": {
                "valida": val.valida, "tipo": val.tipo, "clave": val.normalizada, "motivo": val.motivo,
                "verificador": val.tipo in TIPOS_CON_VERIFICADOR, "solo_estructura": val.solo_estructura,
                "titular": v.titular.nombre if v.titular else None,
                "institucion": v.titular.institucion if v.titular else None,
                "usuario_interno": v.titular.usuario_interno if v.titular else None,
                "banco": banco_por_clave(self.pedido.pais, val.tipo, val.normalizada) if val.valida else None,
                "coincidencia_nombre": v.coincidencia_nombre, "sugerencia": v.sugerencia,
                "avisos": [{"codigo": a.codigo, "severidad": a.severidad, "texto": a.texto} for a in v.avisos],
            },
            "tasa": {
                "moneda": t.moneda, "referencia": str(t.referencia), "conversion": str(t.conversion), "fuente": t.fuente,
                "actualizada": t.actualizada.isoformat() if t.actualizada else None, "en_vivo": t.en_vivo,
            },
            "rutas": [r.a_dict() for r in self.rutas],
            "recomendada": self.recomendada,
            "ahorro_usd": str(self.ahorro_usd),
            "riesgo": self.riesgo.a_dict(),
            "bloqueos": self.bloqueos,
            "puede_enviar": not self.bloqueos,
            "saldo_usd": str(self.saldo_usd),
        }


def hora_brasil(ahora: datetime | None = None) -> int:
    return (ahora or timezone.now()).astimezone(ZoneInfo("America/Sao_Paulo")).hour


DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


def eta_banco(pais: str) -> str:
    """Fecha estimada de una transferencia bancaria tradicional: 3 días hábiles con los feriados del país destino."""
    hoy = timezone.now().astimezone(ZoneInfo(PAISES[pais]["zona"])).date()
    llega = sumar_dias_habiles(pais, hoy, 3)
    return f"3 días hábiles: llega el {DIAS[llega.weekday()]} {llega:%d/%m}"


def analizar(usuario, pedido: Pedido, senal_ia: dict | None = None) -> Analisis:
    p = PAISES[pedido.pais]
    verif = verificar(pedido.pais, pedido.clave, pedido.nombre, buscar_titular, buscar_usuario, buscar_en_registro)
    tasa = obtener_tasa(p["moneda"])
    rutas, rec_id = cotizar(
        monto=pedido.monto, moneda=pedido.moneda, pais=pedido.pais, verificacion=verif, tasa=tasa,
        estado_red=estado_red(pedido.pais), hora_brasil=hora_brasil(), preferencia=pedido.preferencia,
        eta_banco=eta_banco(pedido.pais),
    )
    rec = next((r for r in rutas if r.id == rec_id), None)
    referencia_envio = rec or next((r for r in rutas if r.seleccionable), rutas[-1])
    envia = referencia_envio.envia_usd

    clave = verif.validacion.normalizada
    conocido = perfil.destinatario_conocido(usuario, pedido.pais, clave)
    promedio = perfil.promedio_envios(usuario)
    patrones = detectar_patrones(pedido.texto_pedido, pedido.mensaje_contexto)
    puntos_ml = perfil.puntos_modelo({
        "envia_usd": envia,
        "ratio_promedio": (envia / promedio) if promedio else 0,
        "destinatario_nuevo": 0 if conocido else 1,
        "nombre_no_coincide": 1 if verif.coincidencia_nombre == "no_coincide" else 0,
        "patrones_estafa": len(patrones),
        "hora_local": timezone.localtime().hour,
        "envios_24h": perfil.envios_24h(usuario),
    })
    riesgo = evaluar_riesgo(
        texto_pedido=pedido.texto_pedido, mensaje_contexto=pedido.mensaje_contexto, verificacion=verif,
        envia_usd=envia, promedio_usd=promedio, destinatario_conocido=conocido, senal_ia=senal_ia, puntos_modelo=puntos_ml,
    )

    bloqueos = [{"codigo": a.codigo, "texto": a.texto} for a in verif.avisos if a.severidad == "bloqueo"]
    if rec is None:
        for r in rutas:
            if r.seleccionable:
                for b in r.bloqueos:
                    if all(x["codigo"] != b["codigo"] for x in bloqueos):
                        bloqueos.append(b)
        if not bloqueos:
            bloqueos.append({"codigo": "SIN_RUTA", "texto": "No hay una ruta disponible para este envío ahora."})

    saldo = usuario.cuenta("USD").saldo
    if rec and rec.envia_usd > saldo:
        bloqueos.append({"codigo": "SALDO_INSUFICIENTE", "texto": f"Necesitas US$ {rec.envia_usd} y tienes US$ {saldo}."})

    banco = next(r for r in rutas if r.id == "banco")
    ahorro = max(Decimal("0"), banco.costo_usd - rec.costo_usd) if rec else Decimal("0")
    return Analisis(pedido, verif, tasa, rutas, rec_id, riesgo, bloqueos, ahorro, saldo)


# ---------- Casos de uso ----------
def evaluar(usuario, pedido: Pedido, senal_ia: dict | None = None) -> Envio:
    a = analizar(usuario, pedido, senal_ia)
    ahora = timezone.now()
    v = a.verificacion
    envio = Envio.objects.create(
        usuario=usuario, estado="en_pausa" if a.riesgo.nivel == "alto" else "evaluado",
        texto_pedido=pedido.texto_pedido, mensaje_contexto=pedido.mensaje_contexto,
        monto=pedido.monto, moneda=pedido.moneda, pais=pedido.pais, clave_ingresada=pedido.clave,
        nombre_indicado=pedido.nombre, preferencia=pedido.preferencia,
        clave=v.validacion.normalizada or "", tipo_clave=v.validacion.tipo,
        titular=v.titular.nombre if v.titular else "", institucion=v.titular.institucion if v.titular else "",
        evaluacion=a.a_dict(), senal_ia=senal_ia, riesgo_nivel=a.riesgo.nivel, riesgo_puntaje=a.riesgo.puntaje,
        vigente_hasta=ahora + VIGENCIA,
        pausa_hasta=ahora + PAUSA_RIESGO_ALTO if a.riesgo.nivel == "alto" else None,
    )
    if a.riesgo.nivel == "alto":
        avisos.pedir_confirmacion(envio)  # segundo canal: botones en Telegram si está vinculado
    return envio


def _cambio_relevante(antes: dict, despues: Ruta) -> bool:
    for campo, nuevo in (("envia_usd", despues.envia_usd), ("recibe_monto", despues.recibe_monto)):
        viejo = Decimal(str(antes[campo]))
        if viejo == 0:
            if nuevo != 0:
                return True
        elif abs(nuevo - viejo) / viejo > TOLERANCIA_COTIZACION:
            return True
    return False


def ejecutar(envio: Envio, ruta_id: str | None, confirmaciones: dict) -> Envio:
    if envio.estado not in ("evaluado", "en_pausa"):
        raise EstadoInvalido()
    usuario = envio.usuario
    a = analizar(usuario, Pedido.de_envio(envio), envio.senal_ia)

    if a.bloqueos:
        raise EnvioBloqueado(a.bloqueos[0]["texto"], extra={"bloqueos": a.bloqueos})
    ruta = a.ruta(ruta_id)
    if not ruta or not ruta.seleccionable or not ruta.disponible:
        raise EnvioBloqueado("La ruta elegida no está disponible.")

    # Cotización: dentro de la vigencia se respeta lo mostrado; vencida, se recotiza.
    mostrada = next((r for r in envio.evaluacion.get("rutas", []) if r["id"] == ruta.id), None)
    ahora = timezone.now()
    if mostrada and ahora <= envio.vigente_hasta:
        envia, recibe = Decimal(str(mostrada["envia_usd"])), Decimal(str(mostrada["recibe_monto"]))
    elif mostrada is None or _cambio_relevante(mostrada, ruta):
        envio.evaluacion = a.a_dict()
        envio.vigente_hasta = ahora + VIGENCIA
        envio.save(update_fields=["evaluacion", "vigente_hasta", "actualizado"])
        raise CotizacionCambio(extra={"envio": envio.pk})
    else:
        envia, recibe = ruta.envia_usd, ruta.recibe_monto

    # Fricción proporcional al riesgo, exigida por el servidor.
    nivel = a.riesgo.nivel
    if nivel == "medio" and not confirmaciones.get("respondio_pregunta"):
        raise ConfirmacionRequerida("Antes de enviar, responde la pregunta de seguridad.", extra={"pregunta": a.riesgo.pregunta})
    if nivel == "alto":
        if usuario.telegram_chat_id:
            # Con Telegram vinculado, la confirmación tiene que llegar por ese segundo canal.
            if not envio.confirmado_segundo_canal:
                raise ConfirmacionRequerida(
                    "Envío en pausa de seguridad: confírmalo desde el mensaje que te enviamos por Telegram.",
                    extra={"pregunta": a.riesgo.pregunta, "canal": "telegram"},
                )
            if not confirmaciones.get("acepta_riesgo"):
                raise ConfirmacionRequerida("Confirma que entiendes el riesgo de este envío.", extra={"pregunta": a.riesgo.pregunta, "canal": "telegram"})
        elif not (confirmaciones.get("verifico_otro_canal") and confirmaciones.get("acepta_riesgo")):
            raise ConfirmacionRequerida("Envío en pausa de seguridad: confirma que verificaste por otro canal.", extra={"pregunta": a.riesgo.pregunta, "canal": "app"})
        pausa = envio.pausa_hasta or (envio.creado + PAUSA_RIESGO_ALTO)
        if ahora < pausa:
            faltan = int((pausa - ahora).total_seconds()) + 1
            raise ConfirmacionRequerida(f"Pausa de seguridad: podrás confirmar en {faltan} s.", extra={"espera_segundos": faltan})

    with transaction.atomic():
        bloqueado = Envio.objects.select_for_update().get(pk=envio.pk)
        if bloqueado.estado not in ("evaluado", "en_pausa"):
            raise EstadoInvalido()
        cuenta = usuario.cuenta("USD")
        libro.mover(cuenta, -envia, "envio", envio=bloqueado, descripcion=f"Envío a {bloqueado.titular or bloqueado.clave}")
        bloqueado.ruta, bloqueado.envia_usd, bloqueado.recibe_monto = ruta.id, envia, recibe
        bloqueado.recibe_moneda = ruta.recibe_moneda
        bloqueado.confirmaciones = {k: bool(v) for k, v in confirmaciones.items()}
        resultado = proveedor().ejecutar(bloqueado)
        if not resultado.exito:
            libro.mover(cuenta, envia, "reverso", envio=bloqueado, descripcion="Devolución: el envío no se pudo completar")
            bloqueado.estado, bloqueado.motivo = "rechazado", resultado.detalle[:200]
        else:
            bloqueado.estado, bloqueado.referencia = "completado", resultado.referencia
            bloqueado.ejecutado_en = timezone.now()
            bloqueado.destinatario, _ = Destinatario.objects.update_or_create(
                usuario=usuario, pais=bloqueado.pais, clave=bloqueado.clave,
                defaults={
                    "tipo_clave": bloqueado.tipo_clave, "titular": bloqueado.titular, "institucion": bloqueado.institucion,
                    "apodo": bloqueado.nombre_indicado[:80], "ultimo_envio": bloqueado.ejecutado_en,
                },
            )
        bloqueado.save()
        if bloqueado.estado == "completado":
            avisos.avisar_completado(bloqueado)
    return bloqueado


def cancelar(envio: Envio) -> Envio:
    if envio.estado not in ("evaluado", "en_pausa"):
        raise EstadoInvalido()
    envio.estado = "cancelado"
    envio.save(update_fields=["estado", "actualizado"])
    return envio
