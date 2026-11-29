"""Motor de riesgo reglas-v2 (R1–R12). Explicable, determinista y con fricción proporcional.

Se guarda en mandale.evaluacion_riesgo: reglas_cumplidas = [{"regla", "puntos"}], senales_texto = frases que ve
la persona (docs/contratos_api.md §7.3). Niveles: bajo < 30 ≤ medio < 70 ≤ alto.

| Regla | Qué mira | Puntos |
|---|---|---|
| R1 | Monto ≥ 3 veces el promedio (25) o mayor al umbral del perfil, p95 o 300 USD (20) | 20–25 |
| R2 | Destinatario agregado hace menos de 1 hora (25) o sin envíos completados (15); usa fecha_alta | 15–25 |
| R3 | País de destino al que nunca envió | 10 |
| R4 | Dispositivo nuevo o no confiable (X-Dispositivo) | 10 |
| R5 | Salió y volvió a la app 3 veces o más durante el envío | 15 |
| R6 | Patrón de estafa en el mensaje (falso familiar, soporte, reclutador, inversión, vendedor…) | 30 |
| R7 | Urgencia o secreto en el mensaje | 15 |
| R8 | Fraccionamiento: lo enviado al mismo destinatario nuevo en 24 h supera el umbral | 20 |
| R9 | Pegó el número de cuenta en vez de elegir un contacto | 20 |
| R10 | Propósito frecuente en estafas: trabajo, inversión o "me lo pidieron por mensaje" | 30 |
| R11 | Probabilidad del modelo XGBoost (riesgo.joblib) | 0–25 |
| R12 | Envío a un destinatario nuevo dentro de las 24 h de un desembolso de crédito (patrón de cuenta tomada) | 25 |

Con la semilla de Valeria: 200 USD a Mamá = 0 (bajo); 800 USD a alguien agregado hace minutos, con la cuenta
pegada y 3 cambios de pestaña = 85 (alto), como en el contrato.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from apps.envios.dominio.destinatario import sin_tildes

VERSION_REGLAS = "reglas-v2"
UMBRAL_MEDIO, UMBRAL_ALTO = 30, 70
PROPOSITOS = ["familia", "compra", "servicio", "trabajo", "inversion", "pedido_por_mensaje"]
PROPOSITOS_RIESGOSOS = {"trabajo": "trabajo", "inversion": "una inversión", "pedido_por_mensaje": "un pedido que te llegó por mensaje"}
PARCIAL_MAXIMO_USD = Decimal("100")


@dataclass
class Patron:
    tipo_estafa: str | None  # valores de reporte_fraude.tipo_estafa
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


def detectar_patrones(*textos: str) -> list[Patron]:
    t = sin_tildes(" \n ".join(x for x in textos if x))
    return [p for p in PATRONES if any(f in t for f in p.frases)]


def hay_urgencia(*textos: str) -> bool:
    t = sin_tildes(" \n ".join(x for x in textos if x))
    return any(f in t for f in URGENCIA)


@dataclass
class Perfil:
    """Lo que se usó para evaluar (evaluacion_riesgo.perfil_snapshot)."""

    n_envios: int = 0
    promedio_usd: Decimal | None = None
    umbral_usd: Decimal = Decimal("300")
    paises_conocidos: list[str] = field(default_factory=list)
    destinatario_conocido: bool = False
    minutos_desde_alta: int | None = None
    total_24h_destinatario_usd: Decimal = Decimal("0")
    dispositivo_conocido: bool | None = None  # None = no se informó X-Dispositivo
    horas_desde_desembolso: float | None = None  # último desembolso de crédito (R12); None = no hay

    def a_dict(self) -> dict:
        return {
            "n_envios": self.n_envios, "promedio_usd": str(self.promedio_usd) if self.promedio_usd is not None else None,
            "umbral_usd": str(self.umbral_usd), "paises_conocidos": self.paises_conocidos,
            "destinatario_conocido": self.destinatario_conocido, "minutos_desde_alta": self.minutos_desde_alta,
            "total_24h_destinatario_usd": str(self.total_24h_destinatario_usd), "dispositivo_conocido": self.dispositivo_conocido,
            "horas_desde_desembolso": self.horas_desde_desembolso,
        }


@dataclass
class Evaluacion:
    puntaje: int
    nivel: str
    reglas: list[dict]
    senales: list[str]
    tipo_estafa: str | None
    probabilidad_modelo: Decimal | None
    pedir_proposito: bool
    opciones: list[str]
    monto_parcial_max_usd: Decimal | None


def nivel_para(puntaje: int) -> str:
    return "alto" if puntaje >= UMBRAL_ALTO else "medio" if puntaje >= UMBRAL_MEDIO else "bajo"


def evaluar(
    *, monto_usd: Decimal, pais: str, perfil: Perfil, comportamiento: dict | None = None, pego_identificador: bool = False,
    mensaje: str = "", proposito: str | None = None, probabilidad_modelo: Decimal | None = None,
) -> Evaluacion:
    reglas: list[dict] = []
    senales: list[str] = []

    def suma(regla: str, puntos: int, texto: str):
        reglas.append({"regla": regla, "puntos": puntos})
        senales.append(texto)

    prom = perfil.promedio_usd
    if prom and monto_usd >= prom * 3:
        veces = int((monto_usd / prom).to_integral_value(rounding=ROUND_HALF_UP))
        suma("R1", 25, f"Es {veces} veces lo que sueles enviar ({prom:.0f} USD).")
    elif monto_usd > perfil.umbral_usd:
        suma("R1", 20, f"Es más de lo que sueles enviar (hasta {perfil.umbral_usd:.0f} USD).")

    if perfil.minutos_desde_alta is not None and perfil.minutos_desde_alta < 60:
        m = perfil.minutos_desde_alta
        cuando = "instantes" if m <= 0 else f"{m} minuto{'s' if m != 1 else ''}"
        suma("R2", 25, f"Agregaste a esta persona hace {cuando}.")
    elif not perfil.destinatario_conocido:
        suma("R2", 15, "Es la primera vez que le envías a esta persona.")

    if perfil.n_envios > 0 and pais not in perfil.paises_conocidos:
        suma("R3", 10, "Nunca enviaste a este país.")
    if perfil.dispositivo_conocido is False:
        suma("R4", 10, "Estás usando un dispositivo que no reconocemos.")

    c = comportamiento or {}
    cambios = int(c.get("cambios_pestana") or 0)
    if cambios >= 3:
        suma("R5", 15, f"Saliste y volviste a la app {cambios} veces durante el envío.")

    patrones = detectar_patrones(mensaje)
    if patrones:
        suma("R6", 30, f"{patrones[0].nombre}: {patrones[0].explicacion}")
    if hay_urgencia(mensaje):
        suma("R7", 15, "La presión por pagar ya o en secreto es una señal típica: te quita tiempo para verificar.")

    if not perfil.destinatario_conocido and perfil.total_24h_destinatario_usd > 0 \
            and perfil.total_24h_destinatario_usd + monto_usd > perfil.umbral_usd:
        suma("R8", 20, "Con este envío, lo mandado a esta persona nueva en 24 horas supera tu monto habitual.")

    if c.get("pego_cuenta") or pego_identificador:
        suma("R9", 20, "Pegaste el número de cuenta en vez de elegir un contacto.")

    if proposito in PROPOSITOS_RIESGOSOS:
        suma("R10", 30, f"Dijiste que es por {PROPOSITOS_RIESGOSOS[proposito]}: es uno de los motivos más usados en estafas.")

    if probabilidad_modelo is not None:
        puntos = max(0, min(25, round(float(probabilidad_modelo) * 25)))
        if puntos:
            suma("R11", puntos, "El modelo de riesgo ve este envío como atípico para tu historial.")

    h = perfil.horas_desde_desembolso
    if h is not None and h < 24 and not perfil.destinatario_conocido:
        suma("R12", 25, "Recibiste un crédito hace menos de un día y lo envías a alguien nuevo: así suele empezar el "
                        "robo de una cuenta. Verifica que fuiste tú quien pidió el crédito.")

    puntaje = min(100, sum(r["puntos"] for r in reglas))
    nivel = nivel_para(puntaje)
    pedir = nivel == "medio" and proposito is None
    opciones = {"bajo": ["confirmar", "cancelar"], "alto": ["cancelar", "esperar", "parcial"]}.get(
        nivel, ["responder_proposito", "cancelar"] if pedir else ["confirmar", "cancelar"])
    parcial = min(PARCIAL_MAXIMO_USD, prom) if nivel == "alto" and prom else (PARCIAL_MAXIMO_USD if nivel == "alto" else None)
    return Evaluacion(puntaje, nivel, reglas, senales, patrones[0].tipo_estafa if patrones else None, probabilidad_modelo,
                      pedir, opciones, parcial.quantize(Decimal("0.01")) if parcial is not None else None)
