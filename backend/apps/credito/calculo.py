"""Matemática del crédito (docs/PLAN_CREDITO_E_INVERSIONES.md §5.4). Funciones puras en Decimal.

Es la misma de ml/personas_credito.py (la semilla): las pruebas comparan ambas con el crédito de Martín.
"""
from __future__ import annotations

from datetime import date
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

D = Decimal
Q2 = D("0.01")
Q6 = D("0.000001")


def q2(x) -> Decimal:
    return D(x).quantize(Q2, rounding=ROUND_HALF_UP)


def q6(x) -> Decimal:
    return D(x).quantize(Q6, rounding=ROUND_HALF_UP)


def piso2(x) -> Decimal:
    return D(x).quantize(Q2, rounding=ROUND_DOWN)


def sumar_meses(d: date, n: int) -> date:
    """Mismo día del mes, n meses después (días 29–31 pasan al 28 para que todos los meses lo tengan)."""
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, min(d.day, 28))


def cuota_base(monto: Decimal, tna: Decimal, meses: int) -> Decimal:
    """Cuota fija de capital + interés del sistema francés: P · i / (1 − (1 + i)^−n)."""
    i = tna / 12
    return q2(monto * i / (1 - (1 + i) ** -meses))


def cronograma_frances(monto: Decimal, tna: Decimal, meses: int, seguro: Decimal, iva: Decimal,
                       inicio: date, primer_numero: int = 1) -> list[dict]:
    """Cuotas con capital, interés, IVA sobre el interés y seguro sobre el saldo. La última ajusta el redondeo."""
    i = tna / 12
    base = cuota_base(monto, tna, meses)
    saldo, filas = monto, []
    for k in range(1, meses + 1):
        interes = q2(saldo * i)
        capital = q2(saldo if k == meses else base - interes)
        fila = {"numero": primer_numero + k - 1, "vencimiento": sumar_meses(inicio, k), "capital": capital,
                "interes": interes, "iva": q2(interes * iva), "seguro": q2(saldo * seguro)}
        fila["total"] = fila["capital"] + fila["interes"] + fila["iva"] + fila["seguro"]
        filas.append(fila)
        saldo -= capital
    return filas


def tasa_anual_efectiva(mensual: Decimal) -> Decimal:
    return q6((1 + mensual) ** 12 - 1)


def tir_anual(neto: Decimal, cuotas: list[Decimal]) -> Decimal:
    """TIR mensual de (−neto, cuota_1, …, cuota_n) por bisección, anualizada (CFT efectivo anual)."""
    def vp(r: Decimal) -> Decimal:
        return sum((c / (1 + r) ** (k + 1) for k, c in enumerate(cuotas)), D(0)) - neto
    lo, hi = D(0), D(1)
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if vp(mid) > 0 else (lo, mid)
    return tasa_anual_efectiva((lo + hi) / 2)


def valor_presente(cuota: Decimal, tasa_mensual: Decimal, meses: int) -> Decimal:
    if tasa_mensual == 0:
        return cuota * meses
    return cuota * (1 - (1 + tasa_mensual) ** -meses) / tasa_mensual


def condiciones(monto: Decimal, plazo: int, tarifa, parametro, inicio: date) -> dict:
    """Todo lo que se muestra antes de aceptar: cuota, TNA, TEA, CFT, costos y cronograma.

    `costo_tope` es la tasa que se compara con el tope del país: TEA más la comisión de otorgamiento,
    sin seguro ni impuestos (docs/contratos_api.md §13).
    """
    filas = cronograma_frances(monto, tarifa.tna, plazo, tarifa.seguro_mensual, parametro.iva_interes, inicio)
    otorgamiento = q2(monto * tarifa.comision_otorgamiento)
    impuestos = q2(monto * parametro.impuesto_desembolso)
    neto = monto - otorgamiento - impuestos
    return {
        "monto": monto, "plazo_meses": plazo, "tna": q6(tarifa.tna), "tea": tasa_anual_efectiva(tarifa.tna / 12),
        "cft": tir_anual(neto, [f["total"] for f in filas]),
        "costo_tope": tir_anual(monto - otorgamiento, [f["capital"] + f["interes"] for f in filas]),
        "cuota": filas[0]["total"], "total_a_pagar": sum((f["total"] for f in filas), D(0)),
        "otorgamiento": otorgamiento, "impuestos": impuestos, "monto_neto": neto, "cronograma": filas,
    }


def punitorio(capital_vencido: Decimal, tna: Decimal, factor: Decimal, dias: int) -> Decimal:
    """Interés punitorio diario sobre el capital vencido: TNA × factor del país / 365 por día de atraso."""
    if dias <= 0 or capital_vencido <= 0:
        return D(0)
    return q2(capital_vencido * tna * factor / 365 * dias)
