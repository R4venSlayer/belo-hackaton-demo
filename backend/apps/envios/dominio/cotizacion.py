"""Cotización de un envío (docs/contratos_api.md §7.2; semántica de montos en docs/modelo_datos.md §3.7).

- monto_usd = lo enviado SIN comisión; comision_usd aparte; el débito es la suma.
- modo "envia": el monto está en USD; modo "recibe": el monto es lo que tiene que llegar en la moneda destino.
- tasa = unidades de la moneda destino por cada USD enviado (tasa del proveedor menos su margen).
Todo el dinero se calcula con Decimal. La tasa llega inyectada (apps.proveedor.tasas).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from .paises import PAISES

LIMITE_PIX_NOCTURNO_BRL = Decimal("1000")  # límite por defecto para personas, de 20 h a 6 h
MARGEN = Decimal("0.005")  # margen del proveedor sobre la tasa de venta del dólar digital
COMISION = {"dolar_digital_qr": Decimal("0.50"), "transferencia_bancaria": Decimal("4.00")}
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


@dataclass
class Cotizacion:
    monto_usd: Decimal
    moneda_destino: str
    tasa: Decimal
    rutas: list[Ruta]
    referencia_costo_usd: Decimal

    def ruta(self, nombre: str | None) -> Ruta | None:
        if nombre:
            return next((r for r in self.rutas if r.ruta == nombre), None)
        return next((r for r in self.rutas if r.recomendada), None)


def q(valor: Decimal, decimales: int = 2, modo=ROUND_HALF_UP) -> Decimal:
    return valor.quantize(Decimal(1).scaleb(-decimales), rounding=modo)


def es_noche_pix(hora: int) -> bool:
    return hora >= 20 or hora < 6


def cotizar(
    *, monto: Decimal, modo: str, pais: str, tasa: Tasa, estado_red: str = "ok", hora_brasil: int | None = None,
    llega_bancaria: str = "1 día hábil",
) -> Cotizacion:
    p = PAISES[pais]
    dec = p["decimales"]
    tasa_neta = q(tasa.conversion * (1 - MARGEN), 6)
    if modo == "recibe":
        monto_usd = q(monto / tasa_neta, 2, ROUND_CEILING)  # hacia arriba: que llegue al menos lo pedido
        monto_destino = q(monto, dec)
    else:
        monto_usd = q(monto)
        monto_destino = q(monto_usd * tasa_neta, dec)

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
    for r in (qr, banco):
        if r.disponible:
            r.recomendada = True  # la más barata disponible (las rutas están ordenadas por comisión)
            break
    return Cotizacion(monto_usd, p["moneda"], tasa_neta, [qr, banco], q(BANCO_FIJO_USD + monto_usd * BANCO_SPREAD))
