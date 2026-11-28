"""Cotiza las rutas de un envío (operacion.ruta) y recomienda la mejor según la preferencia de la persona.

Semántica de docs/modelo_datos.md §3.7:
- monto_usd = lo enviado SIN comisión (operacion.monto_origen en USD); comision_usd aparte.
- El débito de la cuenta USD es monto_usd + comision_usd.
- tasa_aplicada = unidades de la moneda destino por cada USD enviado.
Todo el dinero se calcula con Decimal. Las tasas llegan inyectadas (ver apps.proveedor.tasas).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from .destinatario import Verificacion
from .paises import PAISES

LIMITE_PIX_NOCTURNO_BRL = Decimal("1000")  # límite por defecto para personas, de 20 h a 6 h

COMISION_QR_USD = Decimal("0.50")
MARGEN_QR = Decimal("0.005")  # margen sobre la tasa de venta del dólar digital
COMISION_BANCO_USD = Decimal("25")
SPREAD_BANCO = Decimal("0.03")
ETA_BANCO_SEGUNDOS = 3 * 24 * 3600


@dataclass
class Tasa:
    moneda: str
    referencia: Decimal  # tasa de mercado (unidades locales por 1 USD)
    conversion: Decimal  # a la que se venden dólares digitales por moneda local
    fuente: str
    actualizada: datetime | None = None
    en_vivo: bool = False


@dataclass
class Ruta:
    id: str  # dolar_digital_qr | transferencia_bancaria
    nombre: str
    red: str
    disponible: bool
    monto_usd: Decimal  # enviado sin comisión
    comision_usd: Decimal
    total_usd: Decimal  # lo que sale del saldo
    tasa_aplicada: Decimal
    recibe_monto: Decimal
    recibe_moneda: str
    eta_segundos: int
    eta_texto: str
    exito: Decimal
    costo_usd: Decimal  # comisión + diferencia de cambio frente a la tasa de referencia
    notas: list[str] = field(default_factory=list)
    bloqueos: list[dict] = field(default_factory=list)

    def a_dict(self) -> dict:
        d = asdict(self)
        return {k: str(v) if isinstance(v, Decimal) else v for k, v in d.items()}


def q(valor: Decimal, decimales: int = 2, modo=ROUND_HALF_UP) -> Decimal:
    return valor.quantize(Decimal(1).scaleb(-decimales), rounding=modo)


def eta_texto(segundos: int) -> str:
    if segundos < 60:
        return "en segundos"
    if segundos < 3600:
        return f"en ~{round(segundos / 60)} min"
    if segundos < 24 * 3600:
        return f"en ~{round(segundos / 3600)} h"
    return "2 a 5 días hábiles"


def es_noche_pix(hora: int) -> bool:
    return hora >= 20 or hora < 6


def _montos(monto: Decimal, moneda: str, tasa_neta: Decimal, dec: int) -> tuple[Decimal, Decimal]:
    """(monto_usd, recibe). Monto en USD: se convierte. Monto en moneda local: es lo que tiene que llegar."""
    if moneda == "USD":
        monto_usd = q(monto)
        return monto_usd, q(monto_usd * tasa_neta, dec)
    monto_usd = q(monto / tasa_neta, 2, ROUND_CEILING)  # hacia arriba: que llegue al menos lo pedido
    return monto_usd, q(monto, dec)


def cotizar(
    *,
    monto: Decimal,
    moneda: str,
    pais: str,
    verificacion: Verificacion,
    tasa: Tasa,
    estado_red: str = "ok",
    hora_brasil: int | None = None,
    preferencia: str = "equilibrado",
    eta_banco: str | None = None,
) -> tuple[list[Ruta], str | None]:
    p = PAISES[pais]
    dec, local, ref = p["decimales"], p["moneda"], tasa.referencia
    v = verificacion.validacion

    penal = Decimal("0")
    if verificacion.coincidencia_nombre == "parcial":
        penal += Decimal("0.03")
    if verificacion.coincidencia_nombre == "no_coincide":
        penal += Decimal("0.20")
    if any(a.codigo == "TITULAR_DESCONOCIDO" for a in verificacion.avisos):
        penal += Decimal("0.05")
    if v.solo_estructura:
        penal += Decimal("0.01")

    clave_invalida = [] if v.valida else [{"codigo": "CLAVE_INVALIDA", "texto": "Hay que corregir el dato de la cuenta antes de enviar."}]
    rutas: list[Ruta] = []

    # 1) Dólar digital + red local / QR del país destino.
    tasa_qr = tasa.conversion * (1 - MARGEN_QR)
    monto_usd, recibe = _montos(monto, moneda, tasa_qr, dec)
    bloqueos, notas = list(clave_invalida), []
    exito, eta = Decimal("0.985") - penal, p["eta_segundos"]
    if estado_red == "caido":
        bloqueos.append({"codigo": "RED_CAIDA", "texto": f"{p['red']} no está respondiendo en este momento. Intenta más tarde."})
    elif estado_red == "degradado":
        exito -= Decimal("0.15")
        eta *= 20
        notas.append(f"{p['red']} está con demoras: puede tardar más de lo normal.")
    if pais == "BR" and hora_brasil is not None and es_noche_pix(hora_brasil) and recibe > LIMITE_PIX_NOCTURNO_BRL:
        partes = int((recibe / LIMITE_PIX_NOCTURNO_BRL).to_integral_value(rounding=ROUND_CEILING))
        bloqueos.append({
            "codigo": "LIMITE_PIX_NOCTURNO",
            "texto": "De 20 h a 6 h muchos bancos en Brasil limitan cada Pix a R$ 1.000. Este envío lo superaría y el banco de destino podría rechazarlo.",
            "opciones": ["Enviarlo desde las 6:00 de Brasil", f"Dividirlo en {partes} envíos de hasta R$ 1.000"],
        })
    if not tasa.en_vivo:
        notas.append("Cotización con tasa de respaldo: el servicio de tasas en vivo no respondió.")
    rutas.append(Ruta(
        id="dolar_digital_qr", nombre=f"Dólar digital → {p['red']}", red=p["red"], disponible=not bloqueos,
        monto_usd=monto_usd, comision_usd=COMISION_QR_USD, total_usd=monto_usd + COMISION_QR_USD,
        tasa_aplicada=q(tasa_qr, 6), recibe_monto=recibe, recibe_moneda=local, eta_segundos=eta, eta_texto=eta_texto(eta),
        exito=q(max(Decimal("0"), exito), 3), costo_usd=q(monto_usd + COMISION_QR_USD - recibe / ref),
        notas=notas, bloqueos=bloqueos,
    ))

    # 2) Transferencia bancaria internacional: más cara y lenta, sirve también de referencia.
    tasa_banco = ref * (1 - SPREAD_BANCO)
    monto_usd, recibe = _montos(monto, moneda, tasa_banco, dec)
    rutas.append(Ruta(
        id="transferencia_bancaria", nombre="Transferencia bancaria internacional", red="SWIFT",
        disponible=not clave_invalida, monto_usd=monto_usd, comision_usd=COMISION_BANCO_USD,
        total_usd=monto_usd + COMISION_BANCO_USD, tasa_aplicada=q(tasa_banco, 6), recibe_monto=recibe, recibe_moneda=local,
        eta_segundos=ETA_BANCO_SEGUNDOS, eta_texto=eta_banco or eta_texto(ETA_BANCO_SEGUNDOS),
        exito=q(max(Decimal("0"), Decimal("0.90") - penal), 3),
        costo_usd=q(monto_usd + COMISION_BANCO_USD - recibe / ref),
        notas=["Lo que cuesta hoy por un banco tradicional."], bloqueos=list(clave_invalida),
    ))
    return rutas, recomendar(rutas, preferencia)


def recomendar(rutas: list[Ruta], preferencia: str = "equilibrado") -> str | None:
    candidatas = [r for r in rutas if r.disponible]
    if not candidatas:
        return None

    def puntaje(r: Ruta):
        if preferencia == "rapido":
            return (r.eta_segundos, r.costo_usd)
        if preferencia == "barato":
            return (r.costo_usd, r.eta_segundos)
        return (r.costo_usd + (1 - r.exito) * 20 + Decimal(r.eta_segundos) / 3600, 0)

    return min(candidatas, key=puntaje).id
