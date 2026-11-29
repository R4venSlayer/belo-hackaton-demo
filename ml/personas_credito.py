"""
Personas de la demo de crédito e inversiones y serie de valores cuota (docs/PLAN_CREDITO_E_INVERSIONES.md §4 y §6.3).

Lo usa ml/generar_datos.py. Se generan DESPUÉS de Valeria y de los usuarios sintéticos, así no cambian ni las cifras de
Valeria (§12 del contrato) ni los datos del modelo de ML.

  Valeria  perfil B, ingresos en USD verificados                 → crédito en USD (se crea en vivo en la demo)
  Jorge    perfil C, cuenta propia en pesos, 4 meses en la app    → primer crédito escalonado en ARS
  Rosa     perfil D, recibe remesas                               → crédito constructor con su ahorro en USD
  Martín   perfil C, ingresos en COP, crédito con una cuota vencida → mora

TODOS LOS DATOS SON INVENTADOS. Los valores cuota siguen la variación real de cada categoría (ml/calibrar_fondos.py).
"""
from __future__ import annotations

import csv
import json
import math
import random
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

D = Decimal
UTC = timezone.utc
Q2 = D("0.01")
Q6 = D("0.000001")
HOY = datetime(2026, 11, 28, 12, tzinfo=UTC)  # fecha de referencia de la semilla
REFERENCIA = Path(__file__).resolve().parent / "data" / "referencia" / "fondos_referencia.csv"

# Deben coincidir con db/sql/085_datos_credito_inversion.sql
FONDOS = {"liquidez_usd": "liquidez_usd", "renta_fija_usd": "renta_fija_usd", "acciones_ar_usd": "acciones_ar_usd"}
TARIFA_C_COP = {"tna": D("0.22"), "otorgamiento": D("0"), "seguro": D("0.0010"), "monto_max": D("3000000")}
PARAMETRO_CO = {"iva": D("0"), "impuesto": D("0.004")}


def q2(x) -> Decimal:
    return D(x).quantize(Q2, rounding=ROUND_HALF_UP)


def q6(x) -> Decimal:
    return D(x).quantize(Q6, rounding=ROUND_HALF_UP)


def iso(dt) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def sumar_meses(d: date, n: int) -> date:
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, min(d.day, 28))


# ---------------------------------------------------------------------------
# Matemática de crédito (la misma que usará el backend en C1; aquí solo para la semilla)
# ---------------------------------------------------------------------------
def cronograma_frances(monto: Decimal, tna: Decimal, meses: int, seguro: Decimal, iva: Decimal, inicio: date) -> list[dict]:
    """Sistema francés: cuota fija de capital + interés; IVA sobre el interés y seguro sobre el saldo, aparte."""
    i = tna / 12
    base = q2(monto * i / (1 - (1 + i) ** -meses))
    saldo, filas = monto, []
    for k in range(1, meses + 1):
        interes = q2(saldo * i)
        capital = saldo if k == meses else base - interes
        fila = {"numero": k, "vencimiento": sumar_meses(inicio, k).isoformat(), "capital": q2(capital),
                "interes": interes, "iva": q2(interes * iva), "seguro": q2(saldo * seguro)}
        fila["total"] = fila["capital"] + fila["interes"] + fila["iva"] + fila["seguro"]
        filas.append(fila)
        saldo -= q2(capital)
    assert saldo == 0, saldo
    return filas


def tasa_anual_efectiva(mensual: Decimal) -> Decimal:
    return q6((1 + mensual) ** 12 - 1)


def cft(neto: Decimal, cuotas: list[Decimal]) -> Decimal:
    """CFT efectivo anual: TIR mensual de (−neto, cuota_1, …, cuota_n) por bisección, anualizada."""
    def vp(r: Decimal) -> Decimal:
        return sum((c / (1 + r) ** (k + 1) for k, c in enumerate(cuotas)), D(0)) - neto
    lo, hi = D(0), D(1)
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if vp(mid) > 0 else (lo, mid)
    return tasa_anual_efectiva((lo + hi) / 2)


# ---------------------------------------------------------------------------
# Personas
# ---------------------------------------------------------------------------
def _perfil(lb, u, categoria, ingreso, moneda, fuente, inversor, verificado: datetime, obligaciones=D(0)):
    lb.filas["perfil_financiero"].append(dict(
        usuario_id=u, categoria_asesor=categoria, ingreso_mensual_verificado=str(q6(ingreso)), moneda_ingreso=moneda,
        fuente_ingreso=fuente, obligaciones_mensuales=str(q6(obligaciones)), perfil_inversor=inversor,
        verificado_por="ASESOR-014", verificado_en=iso(verificado), vigente_hasta=iso(verificado + timedelta(days=365))))


def generar_personas(lb, tasa) -> dict:
    """Crea Jorge, Rosa y Martín, y el perfil de Valeria. Devuelve los ids por nombre."""
    ids = {}
    f = lambda a, m, d, h=15: datetime(a, m, d, h, tzinfo=UTC)  # noqa: E731

    # Valeria (ya existe): solo el perfil. Sus cifras de la semilla no cambian.
    valeria = "00000000-0000-4000-8000-00000000a1e1"
    _perfil(lb, valeria, "B", D("2400"), "USD", "freelance_exterior", "moderado", f(2025, 10, 14))
    ids["valeria"] = valeria

    # Jorge: migrante en Argentina, cuenta propia en pesos, manda plata a su mamá en Bolivia.
    u = lb.usuario("Jorge Mamani", "AR", "migrante", f(2026, 7, 25), email="jorge@demo.mandale.test")
    lb.cuenta(u, "USD")
    lb.cuenta(u, "ARS")
    disp = lb.dispositivo(u, "Chrome en Android", f(2026, 7, 25), f(2026, 11, 26))
    mama = lb.destinatario(u, "Mamá", "BO", "familia", "billetera", f(2026, 7, 26), ident="59176543210")
    for mes, ars in [(8, "520000"), (9, "610000"), (10, "480000"), (11, "700000")]:
        lb.operacion(u, "ingreso", f(2026, mes, 3, 14), monto_origen=D(ars), moneda_origen="ARS",
                     asientos=[("ARS", D(ars))], monto_usd=q6(D(ars) / tasa("ARS", f(2026, mes, 3))),
                     categoria="ingresos", descripcion="Cobro de trabajos · cuenta propia", dispositivo_id=disp)
        usd = D("100")
        local = q2(usd * tasa("ARS", f(2026, mes, 4)))
        lb.conversion_a_usd(u, f(2026, mes, 4), local, "ARS", usd, disp)
        lb.envio(u, f(2026, mes, 5), D("90"), mama, "BOB", disp, "Mamá", mensaje="Para la casa")
    _perfil(lb, u, "C", D("550000"), "ARS", "cuenta_propia", "conservador", f(2026, 7, 24))
    ids["jorge"] = u

    # Rosa: en Bolivia, recibe remesas de su hijo y ahorra un poco en dólares.
    u = lb.usuario("Rosa Quispe", "BO", "familia", f(2026, 3, 10), email="rosa@demo.mandale.test")
    lb.cuenta(u, "USD")
    lb.cuenta(u, "BOB")
    disp = lb.dispositivo(u, "Chrome en Android", f(2026, 3, 10), f(2026, 11, 25))
    for mes in range(4, 12):
        lb.ingreso(u, f(2026, mes, 6, 14), D("180"), "Remesa de Pablo (hijo)", disp)
        usd = D("150")
        bob = q2(usd * tasa("BOB", f(2026, mes, 7)))
        lb.operacion(u, "conversion", f(2026, mes, 7), monto_origen=usd, moneda_origen="USD", monto_destino=bob,
                     moneda_destino="BOB", monto_usd=usd, tasa_aplicada=q6(usd / bob),
                     asientos=[("USD", -usd), ("BOB", bob)], categoria="conversiones",
                     descripcion="Conversión a bolivianos", dispositivo_id=disp)
    _perfil(lb, u, "D", D("1250"), "BOB", "remesas", "conservador", f(2026, 3, 9))
    ids["rosa"] = u

    # Martín: Colombia, ingresos en pesos colombianos; crédito de 700.000 COP con la cuota 3 vencida.
    u = lb.usuario("Martín Castro", "CO", "freelancer", f(2026, 1, 15), email="martin@demo.mandale.test")
    lb.cuenta(u, "USD")
    lb.cuenta(u, "COP")
    disp = lb.dispositivo(u, "Safari en iPhone", f(2026, 1, 15), f(2026, 11, 27))
    for mes, cop in zip(range(2, 12), ["2800000", "3100000", "2950000", "3300000", "3050000",
                                       "2900000", "3200000", "3150000", "3000000", "3250000"]):
        lb.operacion(u, "ingreso", f(2026, mes, 5, 14), monto_origen=D(cop), moneda_origen="COP",
                     asientos=[("COP", D(cop))], monto_usd=q6(D(cop) / tasa("COP", f(2026, mes, 5))),
                     categoria="ingresos", descripcion="Pago de cliente · Bogotá", dispositivo_id=disp)
    _perfil(lb, u, "C", D("3000000"), "COP", "cuenta_propia", "moderado", f(2026, 1, 14))
    ids["martin"] = u
    _credito_martin(lb, u, tasa)
    return ids


def _credito_martin(lb, u, tasa):
    t = TARIFA_C_COP
    monto, plazo = D("700000"), 6
    otorgado = datetime(2026, 8, 18, 15, tzinfo=UTC)
    filas = cronograma_frances(monto, t["tna"], plazo, t["seguro"], PARAMETRO_CO["iva"], otorgado.date())
    otorgamiento = q2(monto * t["otorgamiento"])
    impuestos = q2(monto * PARAMETRO_CO["impuesto"])
    neto = monto - otorgamiento - impuestos
    tea = tasa_anual_efectiva(t["tna"] / 12)
    costo = cft(neto, [r["total"] for r in filas])
    serial = lambda r: {k: (str(v) if isinstance(v, Decimal) else v) for k, v in r.items()}  # noqa: E731

    evaluacion = lb.nuevo_id()
    factores = [
        {"factor": "categoria_asesor", "puntos": 500, "explicacion": "Perfil verificado por un asesor: categoría C."},
        {"factor": "ingresos_regulares", "puntos": 80, "explicacion": "Recibiste ingresos los últimos 6 meses."},
        {"factor": "estabilidad", "puntos": 30, "explicacion": "Tus ingresos varían poco de un mes a otro."},
        {"factor": "antiguedad", "puntos": 10, "explicacion": "Usas la app hace 7 meses."},
        {"factor": "ahorro", "puntos": 0, "explicacion": "Todavía no tienes ahorro guardado."},
    ]
    puntaje = sum(x["puntos"] for x in factores)
    cuota_maxima = q2(D("0.30") * D("3000000"))
    limite = q2(t["monto_max"] * D("0.25"))  # escalón del primer crédito (categoría C)
    lb.filas["evaluacion_credito"].append(dict(
        id=evaluacion, usuario_id=u, puntaje=puntaje, categoria="C", factores=json.dumps(factores, ensure_ascii=False),
        moneda="COP", ingreso_considerado="3000000.000000", cuota_maxima=str(q6(cuota_maxima)),
        limite=str(q6(limite)), producto="personal", version_reglas="credito-v1",
        creada_en=iso(otorgado - timedelta(minutes=15))))

    oferta = lb.nuevo_id()
    lb.filas["oferta_credito"].append(dict(
        id=oferta, evaluacion_id=evaluacion, usuario_id=u, producto="personal", moneda="COP", monto=str(q6(monto)),
        plazo_meses=plazo, tna=str(q6(t["tna"])), tea=str(tea), cft=str(costo), cuota=str(q6(filas[0]["total"])),
        total_a_pagar=str(q6(sum(r["total"] for r in filas))), otorgamiento=str(q6(otorgamiento)),
        impuestos=str(q6(impuestos)), monto_neto=str(q6(neto)),
        cronograma=json.dumps([serial(r) for r in filas], ensure_ascii=False), estado="aceptada",
        vence_en=iso(otorgado + timedelta(hours=47)), clave_idempotencia=f"gen-{oferta}",
        creada_en=iso(otorgado - timedelta(minutes=10))))

    tasa_cop = tasa("COP", otorgado)
    desembolso = lb.operacion(u, "desembolso", otorgado, monto_origen=monto, moneda_origen="COP", monto_destino=neto,
                              moneda_destino="COP", monto_usd=q6(monto / tasa_cop),
                              comision_usd=q6((otorgamiento + impuestos) / tasa_cop), asientos=[("COP", neto)],
                              categoria="credito", descripcion="Desembolso de crédito personal")
    credito = lb.nuevo_id()
    pagos = {1: datetime(2026, 9, 17, 19, tzinfo=UTC), 2: datetime(2026, 10, 18, 13, tzinfo=UTC)}
    capital_pagado = D(0)
    for r in filas:
        pagada = r["numero"] in pagos
        vencida = not pagada and date.fromisoformat(r["vencimiento"]) < HOY.date()
        lb.filas["cuota"].append(dict(
            id=lb.nuevo_id(), credito_id=credito, numero=r["numero"], vencimiento=r["vencimiento"],
            capital=str(q6(r["capital"])), interes=str(q6(r["interes"])), iva=str(q6(r["iva"])),
            seguro=str(q6(r["seguro"])), punitorio="0.000000", pagado=str(q6(r["total"] if pagada else 0)),
            estado="pagada" if pagada else "vencida" if vencida else "pendiente",
            pagada_en=iso(pagos[r["numero"]]) if pagada else None))
        if pagada:
            capital_pagado += r["capital"]
            fecha = pagos[r["numero"]]
            op = lb.operacion(u, "pago_credito", fecha, monto_origen=r["total"], moneda_origen="COP",
                              monto_usd=q6(r["total"] / tasa("COP", fecha)), asientos=[("COP", -r["total"])],
                              categoria="credito", descripcion=f"Pago de cuota {r['numero']} de {plazo}")
            lb.filas["pago_credito"].append(dict(
                operacion_id=op, credito_id=credito, monto=str(q6(r["total"])), creado_en=iso(fecha),
                imputacion=json.dumps({"punitorio": "0", "interes": str(r["interes"]), "iva": str(r["iva"]),
                                       "seguro": str(r["seguro"]), "capital": str(r["capital"]),
                                       "cuotas": [r["numero"]]})))
    lb.filas["credito"].append(dict(
        id=credito, usuario_id=u, oferta_id=oferta, producto="personal", moneda="COP", monto=str(q6(monto)),
        plazo_meses=plazo, tna=str(q6(t["tna"])), tea=str(tea), cft=str(costo), cuota=str(q6(filas[0]["total"])),
        saldo_capital=str(q6(monto - capital_pagado)), estado="en_mora", operacion_desembolso_id=desembolso,
        cuenta_garantia_id=None, monto_garantia=None, debito_automatico="false", otorgado_en=iso(otorgado),
        cancelado_en=None))


# ---------------------------------------------------------------------------
# Valores cuota: un año de días hábiles, siguiendo la variación real de cada categoría
# ---------------------------------------------------------------------------
MODELO = {"liquidez_usd": (0.0008, 0.0), "renta_fija_usd": (0.003, 0.0005), "acciones_ar_usd": (0.005, 0.012)}


def _habiles(desde: date, hasta: date) -> list[date]:
    return [desde + timedelta(days=k) for k in range((hasta - desde).days + 1)
            if (desde + timedelta(days=k)).isoweekday() < 6]


def generar_valores_cuota(lb) -> None:
    tramos: dict[str, list[dict]] = {}
    if REFERENCIA.exists():
        with open(REFERENCIA, encoding="utf-8") as fh:
            for fila in csv.DictReader(fh):
                tramos.setdefault(fila["categoria"], []).append(fila)
    for fondo, categoria in FONDOS.items():
        media, sigma = MODELO[categoria]
        filas = tramos.get(categoria) or []
        reales = [float(t["variacion"]) for t in filas if t["fuente"] == "argentinadatos"]
        if reales:
            media = sum(reales) / len(reales)
        if not filas:  # sin calibración: 12 tramos mensuales de modelo
            fin = date(2026, 11, 27)
            puntos = [sumar_meses(fin, -12 + k) for k in range(13)]
            filas = [{"desde": a.isoformat(), "hasta": b.isoformat(), "variacion": "", "fuente": "modelo"}
                     for a, b in zip(puntos, puntos[1:])]
        rng = random.Random(f"valor-cuota-{fondo}")
        inicio = date.fromisoformat(filas[0]["desde"])
        while inicio.isoweekday() >= 6:
            inicio -= timedelta(days=1)
        valor = D("1")
        lb.filas["valor_cuota"].append(dict(fondo=fondo, fecha=inicio.isoformat(), valor=str(q6(valor)),
                                            fuente=filas[0]["fuente"]))
        for t in filas:
            dias = [d for d in _habiles(date.fromisoformat(t["desde"]) + timedelta(days=1), date.fromisoformat(t["hasta"]))]
            if not dias:
                continue
            v = float(t["variacion"]) if t["fuente"] == "argentinadatos" else media
            ruido = [rng.gauss(0, sigma) for _ in dias]
            prom = sum(ruido) / len(ruido)
            # El producto de los factores del tramo es exactamente (1 + v): el fin de mes coincide con el dato real.
            base = math.log1p(v) / len(dias)
            acumulado = float(valor)
            for d, e in zip(dias, ruido):
                acumulado *= math.exp(base + e - prom)
                lb.filas["valor_cuota"].append(dict(fondo=fondo, fecha=d.isoformat(), valor=str(q6(acumulado)),
                                                    fuente=t["fuente"]))
            valor = D(str(acumulado))


def verificar(lb) -> None:
    """Invariantes de crédito: saldo de capital = monto − capital pagado; cuotas y pagos coherentes."""
    for c in lb.filas["credito"]:
        cuotas = [q for q in lb.filas["cuota"] if q["credito_id"] == c["id"]]
        assert len(cuotas) == c["plazo_meses"]
        assert sum(D(q["capital"]) for q in cuotas) == D(c["monto"])
        pagado = sum(D(q["capital"]) for q in cuotas if q["estado"] == "pagada")
        assert D(c["saldo_capital"]) == D(c["monto"]) - pagado
        pagos = [p for p in lb.filas["pago_credito"] if p["credito_id"] == c["id"]]
        assert sum(D(p["monto"]) for p in pagos) == sum(D(q["pagado"]) for q in cuotas)
    fechas = [(v["fondo"], v["fecha"]) for v in lb.filas["valor_cuota"]]
    assert len(fechas) == len(set(fechas)), "valor cuota duplicado"
    assert all(date.fromisoformat(v["fecha"]).isoweekday() < 6 for v in lb.filas["valor_cuota"])
