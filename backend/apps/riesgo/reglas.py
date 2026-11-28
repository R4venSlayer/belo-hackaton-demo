"""Reglas de riesgo R1–R11: explicables, deterministas y con fricción proporcional.

La señal de la IA (fase 3) y la del modelo de ML, si existe, solo pueden SUMAR puntos: nunca bajan el riesgo.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from decimal import Decimal

from apps.envios.dominio.destinatario import Verificacion, sin_tildes


@dataclass
class Patron:
    codigo: str
    id: str
    nombre: str
    puntos: int
    frases: list[str]
    explicacion: str


PATRONES = [
    Patron("R1", "familiar_numero_nuevo", "Familiar con número nuevo", 35,
           ["numero nuevo", "cambie de numero", "cambie el numero", "nuevo numero", "se me rompio el celular", "perdi el celular",
            "me robaron el celular", "agenda este numero", "guarda este numero", "no puedo hablar", "no puedo atender"],
           'Alguien dice ser un familiar que "cambió de número" y pide plata. Es la estafa más común por WhatsApp.'),
    Patron("R2", "urgencia", "Urgencia o presión", 15,
           ["urgente", "ya mismo", "ahora mismo", "cuanto antes", "lo antes posible", "hoy sin falta", "antes de que",
            "es una emergencia", "no le digas a nadie", "no le cuentes", "no le digas a"],
           "La presión por pagar ya es una señal típica: te quita tiempo para verificar."),
    Patron("R3", "soporte_falso", "Falso soporte o banco", 35,
           ["soporte tecnico", "tu cuenta sera bloqueada", "desbloquear tu cuenta", "codigo de verificacion", "cuenta de resguardo",
            "cuenta segura", "validar tu identidad", "somos del banco", "area de seguridad"],
           'Ningún banco ni billetera te pide transferir a una "cuenta segura" ni tu código de verificación.'),
    Patron("R4", "inversion_milagro", "Inversión con ganancia garantizada", 30,
           ["duplicar", "duplica", "triplica", "ganancia garantizada", "rendimiento garantizado", "sin riesgo", "retorno asegurado",
            "cripto que paga"],
           "Nadie puede garantizar ganancias altas sin riesgo. Es el gancho de las estafas piramidales."),
    Patron("R5", "pago_adelantado", "Pagar para recibir", 30,
           ["para liberar", "aduana", "paquete retenido", "pagar el envio del premio", "ganaste", "premio", "sorteo",
            "comision para recibir", "impuesto para cobrar", "gastos de gestion"],
           "Si te piden pagar para cobrar un premio, liberar un paquete o recibir un préstamo, casi siempre es estafa."),
    Patron("R6", "romance", "Relación a distancia que pide plata", 25,
           ["pasaje para verte", "para conocernos", "te amo", "mi amor necesito", "visa para viajar", "quede varado", "quede varada"],
           "Personas que conociste en línea y piden plata para viajar o por una emergencia son un patrón frecuente."),
]

FAMILIA_RE = re.compile(r"\b(hijo|hija|mama|papa|hermano|hermana|nieto|nieta|sobrino|sobrina)\b")


@dataclass
class Senal:
    codigo: str
    puntos: int
    texto: str


@dataclass
class Evaluacion:
    puntaje: int
    nivel: str  # bajo | medio | alto
    friccion: str  # ninguna | pregunta | segundo_canal
    pregunta: str
    senales: list[Senal] = field(default_factory=list)
    patrones: list[str] = field(default_factory=list)
    uso_ia: bool = False
    uso_modelo: bool = False

    def a_dict(self):
        return asdict(self)


def detectar_patrones(*textos: str) -> list[Patron]:
    t = sin_tildes(" \n ".join(x for x in textos if x))
    return [p for p in PATRONES if any(f in t for f in p.frases)]


def nivel_para(puntaje: int) -> str:
    return "alto" if puntaje >= 60 else "medio" if puntaje >= 25 else "bajo"


FRICCION = {"bajo": "ninguna", "medio": "pregunta", "alto": "segundo_canal"}


def evaluar(
    *,
    texto_pedido: str,
    mensaje_contexto: str,
    verificacion: Verificacion,
    envia_usd: Decimal,
    promedio_usd: Decimal | None,
    destinatario_conocido: bool,
    senal_ia: dict | None = None,
    puntos_modelo: int = 0,
) -> Evaluacion:
    senales: list[Senal] = []
    patrones = detectar_patrones(texto_pedido, mensaje_contexto)
    for p in patrones:
        senales.append(Senal(p.codigo, p.puntos, f"{p.nombre}: {p.explicacion}"))

    v = verificacion
    if v.validacion.valida and not destinatario_conocido:
        senales.append(Senal("R7", 10, "Es la primera vez que le envías a esta cuenta."))
    if v.coincidencia_nombre == "no_coincide" and v.titular:
        senales.append(Senal("R8", 30, f"La cuenta no es de quien dijiste: es de {v.titular.nombre}."))
    if v.coincidencia_nombre == "parcial" and v.titular:
        senales.append(Senal("R9", 8, f"El titular ({v.titular.nombre}) coincide solo en parte con el nombre que escribiste."))

    dice_familia = bool(FAMILIA_RE.search(sin_tildes(f"{texto_pedido} {mensaje_contexto}")))
    if dice_familia and v.titular and any(p.id == "familiar_numero_nuevo" for p in patrones):
        senales.append(Senal("R10", 15, f"Dice ser un familiar, pero pide que deposites en una cuenta a nombre de {v.titular.nombre}."))

    if promedio_usd and promedio_usd > 0 and envia_usd > promedio_usd * 3:
        senales.append(Senal("R11", 10, f"El monto es más de 3 veces lo que sueles enviar (≈ US$ {promedio_usd:.0f})."))

    uso_ia = False
    if senal_ia and senal_ia.get("nivel") in ("medio", "alto"):
        uso_ia = True
        puntos = {"medio": 15, "alto": 30}[senal_ia["nivel"]]
        if patrones:  # si las reglas ya lo vieron, la IA no suma dos veces
            puntos = round(puntos / 3)
        senales.append(Senal("IA", puntos, senal_ia.get("explicacion") or "La IA encontró señales de estafa en el contexto del pedido."))

    if puntos_modelo > 0:
        senales.append(Senal("ML", puntos_modelo, "El modelo de riesgo ve este envío como atípico para tu historial."))

    puntaje = min(100, sum(s.puntos for s in senales))
    nivel = nivel_para(puntaje)

    if senal_ia and senal_ia.get("pregunta"):
        pregunta = senal_ia["pregunta"]
    elif any(p.id == "familiar_numero_nuevo" for p in patrones):
        pregunta = "¿Llamaste a tu familiar a su número de siempre para confirmar que es quien te escribe?"
    elif v.coincidencia_nombre == "no_coincide" and v.titular:
        pregunta = f"¿Conoces a {v.titular.nombre} y sabes por qué la plata va a su cuenta?"
    else:
        pregunta = "¿Conoces en persona a quien recibe y sabes para qué es esta plata?"

    return Evaluacion(
        puntaje=puntaje, nivel=nivel, friccion=FRICCION[nivel], pregunta=pregunta, senales=senales,
        patrones=[p.id for p in patrones], uso_ia=uso_ia, uso_modelo=puntos_modelo > 0,
    )
