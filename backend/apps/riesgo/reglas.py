"""Reglas de riesgo reglas-v1 (R1–R11): explicables, deterministas y con fricción proporcional.

Se guardan en mandale.evaluacion_riesgo: reglas_cumplidas = [{"regla", "puntos"}], senales_texto = frases.
Las señales de la IA (R10) y del modelo XGBoost (R11) solo pueden SUMAR puntos: nunca bajan el riesgo.

| Regla | Qué mira | Puntos |
|---|---|---|
| R1 | Monto mayor al umbral del perfil (p95, o 300 USD con menos de 5 envíos; v_perfil_envios) | 20 |
| R2 | Destinatario nuevo (fecha_alta en las últimas 24 h o sin envíos completados) | 15 |
| R3 | País de destino al que nunca envió | 10 |
| R4 | Dispositivo nuevo o no confiable | 10 |
| R5 | Comportamiento: pegó la cuenta o cambió de pestaña varias veces | 10 |
| R6 | Patrón de estafa en el pedido o en el mensaje recibido | 30 (35 si hay varios) |
| R7 | Urgencia o secreto | 15 |
| R8 | Fraccionamiento: lo enviado al mismo destinatario nuevo en 24 h supera el umbral | 20 |
| R9 | El nombre no coincide con el titular de la cuenta (parcial: 8) | 30 |
| R10 | La IA (Gemini) ve señales de estafa en el mensaje recibido | 15 / 30 (un tercio si ya pegó R6) |
| R11 | Probabilidad del modelo XGBoost (riesgo.joblib) | 0–25 |
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

from apps.envios.dominio.destinatario import Verificacion, sin_tildes

VERSION_REGLAS = "reglas-v1"


@dataclass
class Patron:
    tipo_estafa: str | None  # valores de reporte_fraude.tipo_estafa (None si el modelo no tiene un tipo)
    nombre: str
    frases: list[str]
    explicacion: str
    que_hacer: str


PATRONES = [
    Patron("falso_familiar", "Familiar con número nuevo",
           ["numero nuevo", "cambie de numero", "cambie el numero", "nuevo numero", "se me rompio el celular",
            "perdi el celular", "me robaron el celular", "agenda este numero", "guarda este numero", "no puedo hablar",
            "no puedo atender"],
           'Alguien dice ser un familiar que "cambió de número" y pide plata. Es la estafa más común por WhatsApp.',
           "Llama a tu familiar a su número de siempre antes de enviar nada."),
    Patron("falso_soporte", "Falso soporte o banco",
           ["soporte tecnico", "tu cuenta sera bloqueada", "desbloquear tu cuenta", "codigo de verificacion",
            "cuenta de resguardo", "cuenta segura", "validar tu identidad", "somos del banco", "area de seguridad"],
           'Ningún banco ni billetera te pide transferir a una "cuenta segura" ni tu código de verificación.',
           "Corta y comunícate con tu banco por los canales oficiales que tú buscas. No compartas códigos."),
    Patron("inversion_falsa", "Inversión con ganancia garantizada",
           ["duplicar", "duplica", "triplica", "ganancia garantizada", "rendimiento garantizado", "sin riesgo",
            "retorno asegurado", "cripto que paga", "ganancias diarias"],
           "Nadie puede garantizar ganancias altas sin riesgo. Es el gancho de las estafas piramidales.",
           "No transfieras. Si quieres invertir, hazlo solo en entidades reguladas que tú verifiques."),
    Patron("falso_reclutador", "Oferta de trabajo que pide pagar",
           ["quedaste seleccionada", "quedaste seleccionado", "fuiste seleccionada", "fuiste seleccionado",
            "proceso de seleccion", "kit de bienvenida", "pago para la capacitacion", "curso obligatorio",
            "mas candidatos esperando", "trabajo desde casa ganando"],
           "Una empresa seria no te cobra para contratarte ni te apura para pagar.",
           "Busca la empresa en su web oficial y llámala desde un número que encuentres tú. No pagues ni compartas datos."),
    Patron("falso_vendedor", "Pagar por adelantado para recibir",
           ["para liberar", "aduana", "paquete retenido", "pagar el envio del premio", "ganaste", "premio", "sorteo",
            "comision para recibir", "impuesto para cobrar", "gastos de gestion", "sena para reservar", "deposito de garantia"],
           "Si te piden pagar para cobrar un premio, liberar un paquete o reservar algo que no viste, casi siempre es estafa.",
           "No pagues por adelantado. Verifica al vendedor o al premio por un canal oficial."),
    Patron(None, "Relación a distancia que pide plata",
           ["pasaje para verte", "para conocernos", "te amo", "mi amor necesito", "visa para viajar", "quede varado", "quede varada"],
           "Personas que conociste en línea y piden plata para viajar o por una emergencia son un patrón frecuente.",
           "No envíes plata a alguien que no conoces en persona."),
]

URGENCIA = ["urgente", "ya mismo", "ahora mismo", "cuanto antes", "lo antes posible", "hoy sin falta", "antes de que",
            "es una emergencia", "no le digas a nadie", "no le cuentes", "no le digas a", "hoy mismo"]

FAMILIA_RE = re.compile(r"\b(hijo|hija|mama|papa|hermano|hermana|nieto|nieta|sobrino|sobrina)\b")

PROPOSITOS = ["familia", "compra", "servicio", "trabajo", "inversion", "pedido_por_mensaje"]


@dataclass
class Perfil:
    """Lo que se usó para evaluar (evaluacion_riesgo.perfil_snapshot)."""

    n_envios: int = 0
    promedio_usd: Decimal | None = None
    umbral_usd: Decimal = Decimal("300")
    paises_conocidos: list[str] = field(default_factory=list)
    destinatario_nuevo: bool = True
    total_24h_destinatario_usd: Decimal = Decimal("0")
    dispositivo_conocido: bool | None = None  # None = no se informó huella

    def a_dict(self) -> dict:
        return {
            "n_envios": self.n_envios, "promedio_usd": str(self.promedio_usd) if self.promedio_usd is not None else None,
            "umbral_usd": str(self.umbral_usd), "paises_conocidos": self.paises_conocidos,
            "destinatario_nuevo": self.destinatario_nuevo, "total_24h_destinatario_usd": str(self.total_24h_destinatario_usd),
            "dispositivo_conocido": self.dispositivo_conocido,
        }


@dataclass
class Evaluacion:
    puntaje: int
    nivel: str  # bajo | medio | alto
    friccion: str  # ninguna | proposito | pausa
    pregunta: str
    reglas: list[dict]  # [{"regla": "R1", "puntos": 20}]
    senales: list[str]
    tipo_estafa: str | None
    probabilidad_modelo: Decimal | None
    uso_ia: bool

    def a_dict(self) -> dict:
        return {
            "puntaje": self.puntaje, "nivel": self.nivel, "friccion": self.friccion, "pregunta": self.pregunta,
            "propositos": PROPOSITOS if self.nivel == "medio" else [], "reglas": self.reglas, "senales": self.senales,
            "tipo_estafa": self.tipo_estafa, "uso_ia": self.uso_ia,
            "probabilidad_modelo": str(self.probabilidad_modelo) if self.probabilidad_modelo is not None else None,
        }


def detectar_patrones(*textos: str) -> list[Patron]:
    t = sin_tildes(" \n ".join(x for x in textos if x))
    return [p for p in PATRONES if any(f in t for f in p.frases)]


def hay_urgencia(*textos: str) -> bool:
    t = sin_tildes(" \n ".join(x for x in textos if x))
    return any(f in t for f in URGENCIA)


def nivel_para(puntaje: int) -> str:
    return "alto" if puntaje >= 60 else "medio" if puntaje >= 25 else "bajo"


def evaluar(
    *,
    texto_pedido: str,
    mensaje_contexto: str,
    verificacion: Verificacion,
    pais: str,
    monto_usd: Decimal,
    perfil: Perfil,
    comportamiento: dict | None = None,
    senal_ia: dict | None = None,
    probabilidad_modelo: Decimal | None = None,
) -> Evaluacion:
    reglas: list[dict] = []
    senales: list[str] = []

    def suma(regla: str, puntos: int, texto: str):
        reglas.append({"regla": regla, "puntos": puntos})
        senales.append(texto)

    if monto_usd > perfil.umbral_usd:
        suma("R1", 20, f"El monto supera lo que sueles enviar (umbral ≈ US$ {perfil.umbral_usd:.0f}).")
    if perfil.destinatario_nuevo:
        suma("R2", 15, "Es la primera vez que le envías a esta cuenta.")
    if perfil.n_envios > 0 and pais not in perfil.paises_conocidos:
        suma("R3", 10, "Nunca enviaste a este país.")
    if perfil.dispositivo_conocido is False:
        suma("R4", 10, "Estás usando un dispositivo que no reconocemos.")
    c = comportamiento or {}
    if c.get("pego_cuenta") or int(c.get("cambios_pestana") or 0) >= 3:
        suma("R5", 10, "Pegaste la cuenta de destino o cambiaste varias veces de pestaña: ¿alguien te está dictando los datos?")

    patrones = detectar_patrones(texto_pedido, mensaje_contexto)
    if patrones:
        p = patrones[0]
        suma("R6", 35 if len(patrones) > 1 else 30, f"{p.nombre}: {p.explicacion}")
    if hay_urgencia(texto_pedido, mensaje_contexto):
        suma("R7", 15, "La presión por pagar ya o en secreto es una señal típica: te quita tiempo para verificar.")
    if perfil.destinatario_nuevo and perfil.total_24h_destinatario_usd + monto_usd > perfil.umbral_usd and perfil.total_24h_destinatario_usd > 0:
        suma("R8", 20, "Con este envío, lo mandado a esta cuenta nueva en 24 horas supera tu monto habitual: parece un envío fraccionado.")

    v = verificacion
    if v.coincidencia_nombre == "no_coincide" and v.titular:
        suma("R9", 30, f"La cuenta no es de quien dijiste: es de {v.titular.nombre}.")
    elif v.coincidencia_nombre == "parcial" and v.titular:
        suma("R9", 8, f"El titular ({v.titular.nombre}) coincide solo en parte con el nombre que escribiste.")
    elif v.titular and FAMILIA_RE.search(sin_tildes(f"{texto_pedido} {mensaje_contexto}")) and any(p.tipo_estafa == "falso_familiar" for p in patrones):
        suma("R9", 15, f"Dice ser un familiar, pero pide que deposites en una cuenta a nombre de {v.titular.nombre}.")

    uso_ia = False
    if senal_ia and senal_ia.get("nivel") in ("medio", "alto"):
        uso_ia = True
        puntos = {"medio": 15, "alto": 30}[senal_ia["nivel"]]
        suma("R10", round(puntos / 3) if patrones else puntos, senal_ia.get("explicacion") or "La IA encontró señales de estafa en el mensaje.")

    if probabilidad_modelo is not None:
        puntos = max(0, min(25, round(float(probabilidad_modelo) * 25)))
        if puntos:
            suma("R11", puntos, "El modelo de riesgo ve este envío como atípico para tu historial.")

    puntaje = min(100, sum(r["puntos"] for r in reglas))
    nivel = nivel_para(puntaje)
    tipo = patrones[0].tipo_estafa if patrones else (senal_ia or {}).get("tipo")

    if senal_ia and senal_ia.get("pregunta"):
        pregunta = senal_ia["pregunta"]
    elif any(p.tipo_estafa == "falso_familiar" for p in patrones):
        pregunta = "¿Llamaste a tu familiar a su número de siempre para confirmar que es quien te escribe?"
    elif v.coincidencia_nombre == "no_coincide" and v.titular:
        pregunta = f"¿Conoces a {v.titular.nombre} y sabes por qué la plata va a su cuenta?"
    elif nivel == "medio":
        pregunta = "¿Para qué es esta plata?"
    else:
        pregunta = "¿Conoces en persona a quien recibe y sabes para qué es esta plata?"

    return Evaluacion(
        puntaje=puntaje, nivel=nivel, friccion={"bajo": "ninguna", "medio": "proposito", "alto": "pausa"}[nivel],
        pregunta=pregunta, reglas=reglas, senales=senales, tipo_estafa=tipo,
        probabilidad_modelo=probabilidad_modelo, uso_ia=uso_ia,
    )
