"""Cotización de un envío (docs/contratos_api.md §7.2; semántica de montos en docs/modelo_datos.md §3.7).

Reglas de docs/PLAN_MULTIMONEDA.md, sección 3 (tasas en "unidades por 1 USD"; USD = 1):

    tasa_mercado    = tasa_destino / tasa_origen
    tasa_aplicada   = tasa_mercado × (1 − MARGEN_CAMBIO)   si origen ≠ destino; tasa_mercado si son iguales (DM4)
    monto_destino   = monto_origen × tasa_aplicada        a los decimales de la moneda destino (tasa SIN redondear)
    monto_usd       = monto_origen / tasa_origen          6 decimales (riesgo, resumen, perfil)
    comision_origen = comision_usd × tasa_origen          a los decimales de la moneda origen (DM2)
    debito_origen   = monto_origen + comision_origen
    cambio_usd      = monto_usd × margen                  2 decimales, mitad hacia arriba
    costo_total_usd = comision_usd + cambio_usd           por ruta

- modo "envia": el monto está en la moneda de origen; modo "recibe": es lo que tiene que llegar en la moneda
  destino, y monto_origen se redondea hacia arriba.
- monto_usd = lo enviado SIN comisión; comision_usd aparte.
- tasa = tasa_aplicada redondeada a 6 decimales (solo referencia: operacion.tasa_aplicada).
Todo el dinero se calcula con Decimal. Las tasas llegan inyectadas (apps.proveedor.tasas, v_tasa_vigente).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from .paises import PAISES

LIMITE_PIX_NOCTURNO_BRL = Decimal("1000")  # límite por defecto para personas, de 20 h a 6 h
MARGEN_CAMBIO = Decimal("0.015")  # único margen de cambio (DM4); solo si la moneda de origen y la de destino difieren
COMISION = {"dolar_digital_qr": Decimal("0.50"), "transferencia_bancaria": Decimal("4.00")}
# Decimales por moneda (los de paises.py; USD 2 y USDT 6, como mandale.moneda)
DECIMALES = {"USD": 2, "USDT": 6, **{p["moneda"]: p["decimales"] for p in PAISES.values()}}
# Referencia del banco tradicional (supuesto del prototipo): fijo + diferencia de cambio
BANCO_FIJO_USD = Decimal("15")
BANCO_SPREAD = Decimal("0.03")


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
    ruta: str
    comision_usd: Decimal
    monto_destino: Decimal
    llega_en: str
    recomendada: bool = False
    disponible: bool = True
    avisos: list[dict] = field(default_factory=list)
    comision_origen: Decimal = Decimal("0")  # la comisión en la moneda de origen
    debito_origen: Decimal = Decimal("0")    # monto_origen + comision_origen: lo que sale de la cuenta
    costo_total_usd: Decimal = Decimal("0")  # comision_usd + cambio_usd
    ahorro_banco_usd: Decimal = Decimal("0")  # referencia del banco − costo_total_usd (mínimo 0)


@dataclass
class Cotizacion:
    monto_usd: Decimal
    moneda_destino: str
    tasa: Decimal
    rutas: list[Ruta]
    referencia_costo_usd: Decimal
    moneda_origen: str = "USD"
    monto_origen: Decimal = Decimal("0")
    tasa_mercado: Decimal = Decimal("0")
    tasa_aplicada: Decimal = Decimal("0")  # sin redondear
    cambio_usd: Decimal = Decimal("0")

    def ruta(self, nombre: str | None) -> Ruta | None:
        if nombre:
            return next((r for r in self.rutas if r.ruta == nombre), None)
        return next((r for r in self.rutas if r.recomendada), None)


def q(valor: Decimal, decimales: int = 2, modo=ROUND_HALF_UP) -> Decimal:
    return valor.quantize(Decimal(1).scaleb(-decimales), rounding=modo)


def tasa_cruzada(tasa_origen: Decimal, tasa_destino: Decimal, distintas: bool) -> tuple[Decimal, Decimal, Decimal]:
    """(tasa_mercado, tasa_aplicada sin redondear, margen). Un solo margen, solo entre monedas distintas (DM4)."""
    tasa_mercado = Decimal(tasa_destino) / Decimal(tasa_origen)
    margen = MARGEN_CAMBIO if distintas else Decimal("0")
    return tasa_mercado, tasa_mercado * (1 - margen), margen


@dataclass
class Conversion:
    desde: str
    hacia: str
    monto_origen: Decimal
    monto_destino: Decimal
    tasa_mercado: Decimal
    tasa_aplicada: Decimal  # sin redondear
    monto_usd: Decimal
    cambio_usd: Decimal
    minimo_origen: Decimal  # 1 USD en la moneda de origen (DM6)

    @property
    def tasa_aplicada_ref(self) -> Decimal:
        return q(self.tasa_aplicada, 6)

    @property
    def alcanza_minimo(self) -> bool:
        return self.monto_origen >= self.minimo_origen


def convertir(*, monto: Decimal, desde: str, hacia: str, tasa_desde: Decimal, tasa_hacia: Decimal) -> Conversion:
    """Conversión entre cuentas propias (M7 de docs/PLAN_MULTIMONEDA.md): la tasa cruzada de M2, sin comisión fija;
    el costo es solo el margen (cambio_usd)."""
    tasa_desde, tasa_hacia = Decimal(tasa_desde), Decimal(tasa_hacia)
    dec_desde, dec_hacia = DECIMALES[desde], DECIMALES[hacia]
    tasa_mercado, tasa_aplicada, margen = tasa_cruzada(tasa_desde, tasa_hacia, desde != hacia)
    monto_origen = q(Decimal(monto), dec_desde)
    monto_usd = q(monto_origen / tasa_desde, 6)
    return Conversion(
        desde=desde, hacia=hacia, monto_origen=monto_origen, monto_destino=q(monto_origen * tasa_aplicada, dec_hacia),
        tasa_mercado=tasa_mercado, tasa_aplicada=tasa_aplicada, monto_usd=monto_usd, cambio_usd=q(monto_usd * margen, 2),
        minimo_origen=q(tasa_desde, dec_desde, ROUND_CEILING),
    )


def es_noche_pix(hora: int) -> bool:
    return hora >= 20 or hora < 6


def cotizar(
    *, monto: Decimal, modo: str, pais: str, tasa_origen: Decimal, tasa_destino: Decimal, moneda_origen: str = "USD",
    estado_red: str = "ok", hora_brasil: int | None = None, llega_bancaria: str = "1 día hábil",
) -> Cotizacion:
    p = PAISES[pais]
    dec, dec_origen = p["decimales"], DECIMALES[moneda_origen]
    tasa_origen, tasa_destino = Decimal(tasa_origen), Decimal(tasa_destino)
    tasa_mercado, tasa_aplicada, margen = tasa_cruzada(tasa_origen, tasa_destino, moneda_origen != p["moneda"])
    if modo == "recibe":
        monto_destino = q(monto, dec)
        monto_origen = q(monto_destino / tasa_aplicada, dec_origen, ROUND_CEILING)  # que llegue al menos lo pedido
    else:
        monto_origen = q(monto, dec_origen)
        monto_destino = q(monto_origen * tasa_aplicada, dec)
    monto_usd = q(monto_origen / tasa_origen, 6)
    cambio_usd = q(monto_usd * margen, 2)

    qr = Ruta("dolar_digital_qr", COMISION["dolar_digital_qr"], monto_destino,
              "segundos" if p["eta_segundos"] < 60 else "minutos")
    banco = Ruta("transferencia_bancaria", COMISION["transferencia_bancaria"], monto_destino, llega_bancaria)
    if estado_red == "caido":
        qr.disponible = False
        qr.avisos.append({"codigo": "red_caida", "texto": f"{p['red']} no está respondiendo ahora. Intenta más tarde."})
    elif estado_red == "degradado":
        qr.llega_en = "más de lo normal"
        qr.avisos.append({"codigo": "red_con_demoras", "texto": f"{p['red']} está con demoras."})
    if pais == "BR" and hora_brasil is not None and es_noche_pix(hora_brasil) and monto_destino > LIMITE_PIX_NOCTURNO_BRL:
        qr.disponible = False
        qr.avisos.append({"codigo": "limite_pix_nocturno",
                          "texto": "De 20 h a 6 h muchos bancos en Brasil limitan cada Pix a R$ 1.000. Envíalo desde las 6:00 o divídelo."})
    referencia = q(BANCO_FIJO_USD + monto_usd * BANCO_SPREAD)
    for r in (qr, banco):
        r.ahorro_banco_usd = max(Decimal("0"), referencia - (r.comision_usd + cambio_usd))
        r.comision_origen = q(r.comision_usd * tasa_origen, dec_origen)
        r.debito_origen = monto_origen + r.comision_origen
        r.costo_total_usd = r.comision_usd + cambio_usd
    for r in (qr, banco):
        if r.disponible:
            r.recomendada = True  # la más barata disponible (las rutas están ordenadas por comisión)
            break
    return Cotizacion(monto_usd, p["moneda"], q(tasa_aplicada, 6), [qr, banco], referencia,
                      moneda_origen=moneda_origen, monto_origen=monto_origen, tasa_mercado=tasa_mercado,
                      tasa_aplicada=tasa_aplicada, cambio_usd=cambio_usd)
