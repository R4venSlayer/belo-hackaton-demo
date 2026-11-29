#!/usr/bin/env python3
"""
Calibra los fondos simulados de Mándale con datos públicos reales (docs/PLAN_CREDITO_E_INVERSIONES.md §6.3).

Fuente: ArgentinaDatos (https://api.argentinadatos.com), valor cuotaparte (vcp) diario de los fondos comunes
de inversión argentinos por categoría, y el dólar MEP (bolsa).

Para cada mes de los últimos 12 calcula la MEDIANA de la variación del valor cuota de los fondos de la categoría
que aparecen en ambas fechas:

  liquidez_usd      mercadoDinero, fondos en dólares (por nombre)
  renta_fija_usd    rentaFija,     fondos en dólares (por nombre)
  acciones_ar_usd   rentaVariable, fondos en pesos, pasados a dólares con el MEP

Si un mes no tiene datos suficientes (menos de MIN_FONDOS fondos comparables), se marca con fuente "modelo"
y el generador usa su modelo determinista para ese mes.

Salida: ml/data/referencia/fondos_referencia.csv (se versiona: el generador corre sin red).
Uso: python ml/calibrar_fondos.py [--hasta 2026-11-27] [--meses 12]

No usa datos de personas; los fondos de Mándale tienen nombres propios y solo siguen la variación de su categoría.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

BASE = "https://api.argentinadatos.com/v1"
USD = re.compile(r"d[oó]lar|usd|u\$s", re.I)
MIN_FONDOS = 20  # meses con menos fondos comparables usan el modelo
CATEGORIAS = {
    "liquidez_usd": ("mercadoDinero", True),
    "renta_fija_usd": ("rentaFija", True),
    "acciones_ar_usd": ("rentaVariable", False),
}
SALIDA = Path(__file__).resolve().parent / "data" / "referencia" / "fondos_referencia.csv"


def _get(ruta: str):
    req = urllib.request.Request(f"{BASE}/{ruta}", headers={"User-Agent": "mandale-prototipo-hackaton"})
    for intento in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(1 + intento)
        except (urllib.error.URLError, TimeoutError):
            time.sleep(1 + intento)
    return None


def _fondos(categoria: str, dia: date, en_dolares: bool) -> tuple[date, dict[str, float]]:
    """Valor cuota por fondo del día pedido o del día hábil anterior con datos (hasta 6 días atrás)."""
    for atras in range(7):
        d = dia - timedelta(days=atras)
        filas = _get(f"finanzas/fci/{categoria}/{d:%Y/%m/%d}") or []
        vcp = {f["fondo"]: float(f["vcp"]) for f in filas
               if f.get("vcp") and not f["fondo"].startswith("Moneda:")
               and bool(USD.search(f["fondo"])) == en_dolares}
        if len(vcp) >= MIN_FONDOS:
            return d, vcp
        time.sleep(0.2)
    return dia, {}


def _mep(dia: date) -> float | None:
    for atras in range(7):
        d = dia - timedelta(days=atras)
        r = _get(f"cotizaciones/dolares/bolsa/{d:%Y/%m/%d}")
        if r and r.get("venta"):
            return float(r["venta"])
    return None


def fechas(hasta: date, meses: int) -> list[date]:
    out = []
    for k in range(meses, -1, -1):
        m = hasta.month - k
        a = hasta.year + (m - 1) // 12
        m = (m - 1) % 12 + 1
        out.append(date(a, m, min(hasta.day, 28)))
    return out


def calibrar(hasta: date, meses: int) -> list[dict]:
    puntos = fechas(hasta, meses)
    filas = []
    for nombre, (categoria, en_dolares) in CATEGORIAS.items():
        previo = None
        for dia in puntos:
            real, vcp = _fondos(categoria, dia, en_dolares)
            mep = None if en_dolares else _mep(real)
            if previo is not None:
                p_dia, p_vcp, p_mep = previo
                comunes = [f for f in vcp if f in p_vcp and p_vcp[f] > 0]
                # Se descartan valores sin actualizar (variación exactamente 0) y saltos imposibles (datos mal cargados)
                variaciones = [v for v in (vcp[f] / p_vcp[f] - 1 for f in comunes) if v != 0 and abs(v) < 0.5]
                if not en_dolares and mep and p_mep:
                    variaciones = [(1 + v) / (mep / p_mep) - 1 for v in variaciones]
                ok = len(variaciones) >= MIN_FONDOS and (en_dolares or (mep and p_mep))
                filas.append({
                    "categoria": nombre, "desde": p_dia.isoformat(), "hasta": real.isoformat(),
                    "variacion": f"{statistics.median(variaciones):.8f}" if ok else "",
                    "n_fondos": len(variaciones), "fuente": "argentinadatos" if ok else "modelo",
                })
                print(f"  {nombre:<16} {p_dia} → {real}  fondos={len(variaciones):>4}  "
                      f"{filas[-1]['variacion'] or 'sin datos (modelo)'}")
            previo = (real, vcp, mep)
    return filas


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--hasta", default="2026-11-27")
    ap.add_argument("--meses", type=int, default=12)
    args = ap.parse_args()
    filas = calibrar(date.fromisoformat(args.hasta), args.meses)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    with open(SALIDA, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["categoria", "desde", "hasta", "variacion", "n_fondos", "fuente"])
        w.writeheader()
        w.writerows(filas)
    reales = sum(1 for f in filas if f["fuente"] == "argentinadatos")
    print(f"calibrar_fondos: {reales} de {len(filas)} meses con datos reales → {SALIDA}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
