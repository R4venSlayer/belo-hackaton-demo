"""Cotiza las rutas posibles para un envío y recomienda la mejor según la preferencia de la persona.

Todo el dinero se calcula con Decimal. Las tasas llegan inyectadas (ver apps.proveedor.tasas).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from .destinatario import Verificacion
from .paises import PAISES

CENT = Decimal("0.01")
LIMITE_PIX_NOCTURNO_BRL = Decimal("1000")  # límite por defecto para personas, de 20 h a 6 h

COMISION_LOCAL_USD = Decimal("0.50")
MARGEN_LOCAL = Decimal("0.005")  # margen sobre la tasa de conversión del dólar digital
BANCO_FIJO_USD = Decimal("25")
BANCO_SPREAD = Decimal("0.03")
BANCO_ETA_SEGUNDOS = 3 * 24 * 3600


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
    id: str
    nombre: str
    red: str
    seleccionable: bool
    disponible: bool
    envia_usd: Decimal
    comision_usd: Decimal
    tasa_aplicada: Decimal | None
    recibe_monto: Decimal
    recibe_moneda: str
    equivalente_local: Decimal
    eta_segundos: int
    eta_texto: str
    exito: Decimal
    costo_usd: Decimal
    notas: list[str] = field(default_factory=list)
    bloqueos: list[dict] = field(default_factory=list)

    def a_dict(self):
        d = asdict(self)
        for k, v in d.items():
            if isinstance(v, Decimal):
                d[k] = str(v)  # dinero exacto: el cliente lo convierte para mostrar
        return d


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


def _envia_para(monto, moneda, tasa_neta, fijo):
    """USD a enviar: si el monto está en USD es directo; si está en moneda local es lo que tiene que llegar."""
    if moneda == "USD":
        return q(monto)
    return q(monto / tasa_neta + fijo, 2, ROUND_CEILING)  # redondea hacia arriba: que llegue al menos lo pedido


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
    dec = p["decimales"]
    local = p["moneda"]
    ref = tasa.referencia
    v = verificacion.validacion
    es_usuario = v.tipo == "USUARIO"

    penal = Decimal("0")
    if verificacion.coincidencia_nombre == "parcial":
        penal += Decimal("0.03")
    if verificacion.coincidencia_nombre == "no_coincide":
        penal += Decimal("0.20")
    if any(a.codigo == "TITULAR_DESCONOCIDO" for a in verificacion.avisos):
        penal += Decimal("0.05")
    if v.solo_estructura:
        penal += Decimal("0.01")

    rutas: list[Ruta] = []

    # 1) Usuario a usuario: gratis, instantáneo, llega en dólares digitales.
    alias = verificacion.titular.usuario_interno if verificacion.titular else None
    if alias:
        envia = q(monto) if moneda == "USD" else q(monto / ref, 2, ROUND_CEILING)
        rutas.append(Ruta(
            id="interno", nombre=f"Usuario a usuario (${alias})", red="Mándale", seleccionable=True, disponible=True,
            envia_usd=envia, comision_usd=Decimal("0"), tasa_aplicada=None, recibe_monto=envia, recibe_moneda="USD",
            equivalente_local=q(envia * ref, dec), eta_segundos=2, eta_texto="al instante",
            exito=max(Decimal("0"), Decimal("0.998") - penal / 2), costo_usd=Decimal("0"),
            notas=[f"Llega en dólares digitales; {verificacion.titular.nombre.split()[0]} puede pasarlos a {local} cuando quiera."],
        ))

    # 2) Dólar digital + red local del país destino.
    if not es_usuario:
        tasa_neta = tasa.conversion * (1 - MARGEN_LOCAL)
        envia = _envia_para(monto, moneda, tasa_neta, COMISION_LOCAL_USD)
        recibe = q(max(Decimal("0"), (envia - COMISION_LOCAL_USD) * tasa_neta), dec, modo=ROUND_HALF_UP)
        if moneda != "USD" and recibe < monto:  # nunca menos de lo pedido por redondeo
            recibe = q(monto, dec)
        bloqueos, notas = [], []
        exito = Decimal("0.985") - penal
        eta = p["eta_segundos"]
        if not v.valida:
            bloqueos.append({"codigo": "CLAVE_INVALIDA", "texto": "Hay que corregir el dato de la cuenta antes de enviar."})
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
            id="local", nombre=f"Dólar digital → {p['red']}", red=p["red"], seleccionable=True, disponible=not bloqueos,
            envia_usd=envia, comision_usd=COMISION_LOCAL_USD, tasa_aplicada=q(tasa_neta, 4), recibe_monto=recibe, recibe_moneda=local,
            equivalente_local=recibe, eta_segundos=eta, eta_texto=eta_texto(eta), exito=max(Decimal("0"), exito),
            costo_usd=q(envia - recibe / ref), notas=notas, bloqueos=bloqueos,
        ))

    # 3) Referencia: transferencia bancaria internacional tradicional (solo para comparar).
    tasa_banco = ref * (1 - BANCO_SPREAD)
    envia = _envia_para(monto, moneda, tasa_banco, BANCO_FIJO_USD)
    recibe = q(max(Decimal("0"), (envia - BANCO_FIJO_USD) * tasa_banco), dec)
    rutas.append(Ruta(
        id="banco", nombre="Transferencia bancaria internacional (referencia)", red="SWIFT", seleccionable=False, disponible=True,
        envia_usd=envia, comision_usd=BANCO_FIJO_USD, tasa_aplicada=q(tasa_banco, 4), recibe_monto=recibe, recibe_moneda=local,
        equivalente_local=recibe, eta_segundos=BANCO_ETA_SEGUNDOS, eta_texto=eta_banco or eta_texto(BANCO_ETA_SEGUNDOS), exito=Decimal("0.90"),
        costo_usd=q(envia - recibe / ref), notas=["Lo que cuesta hoy por un banco tradicional, para comparar."],
    ))

    for r in rutas:
        r.exito = q(r.exito, 3)
    return rutas, recomendar(rutas, preferencia)


def recomendar(rutas: list[Ruta], preferencia: str = "equilibrado") -> str | None:
    candidatas = [r for r in rutas if r.seleccionable and r.disponible]
    if not candidatas:
        return None

    def puntaje(r: Ruta):
        if preferencia == "rapido":
            return (r.eta_segundos, r.costo_usd)
        if preferencia == "barato":
            return (r.costo_usd, r.eta_segundos)
        return (r.costo_usd + (1 - r.exito) * 20 + Decimal(r.eta_segundos) / 3600, 0)

    return min(candidatas, key=puntaje).id
