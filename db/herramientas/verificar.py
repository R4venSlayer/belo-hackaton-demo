"""Chequeos de integridad del esquema mandale (db/PLAN.md §8). Cada consulta debe devolver 0 filas.

Uso:  python db/herramientas/verificar.py [DATABASE_URL]
Termina con código 1 si algún chequeo (que no sea un aviso) falla.
"""
from __future__ import annotations

import os
import sys

import psycopg

CHEQUEOS = [
    ("Saldo de cada cuenta = suma de sus asientos", False, """
        SELECT c.id, c.saldo, COALESCE(SUM(a.monto), 0) AS suma
        FROM mandale.cuenta c LEFT JOIN mandale.asiento a ON a.cuenta_id = c.id
        GROUP BY c.id, c.saldo HAVING c.saldo <> COALESCE(SUM(a.monto), 0)"""),
    ("Envíos y gastos completados tienen asientos", False, """
        SELECT o.id, o.tipo FROM mandale.operacion o
        WHERE o.estado = 'completada' AND o.tipo IN ('envio', 'gasto')
          AND NOT EXISTS (SELECT 1 FROM mandale.asiento a WHERE a.operacion_id = o.id)"""),
    ("Ningún asiento deja saldo negativo", False, """
        SELECT id, cuenta_id, saldo_resultante FROM mandale.asiento WHERE saldo_resultante < 0"""),
    ("Destinatarios dados de alta antes de su primer envío", False, """
        SELECT d.id, d.fecha_alta, MIN(o.fecha) AS primer_envio
        FROM mandale.destinatario d JOIN mandale.operacion o ON o.destinatario_id = d.id
        GROUP BY d.id, d.fecha_alta HAVING d.fecha_alta > MIN(o.fecha)"""),
    ("Monedas usadas en operaciones tienen tasa", False, """
        SELECT DISTINCT m FROM (
            SELECT moneda_origen AS m FROM mandale.operacion
            UNION SELECT moneda_destino FROM mandale.operacion WHERE moneda_destino IS NOT NULL) u
        WHERE NOT EXISTS (SELECT 1 FROM mandale.tasa_cambio t WHERE t.moneda = u.m)"""),
    ("Operaciones pausadas vencidas hace más de 24 h (aviso)", True, """
        SELECT id, disponible_desde FROM mandale.operacion
        WHERE estado = 'pausada' AND disponible_desde < now() - interval '24 hours'"""),
]


def verificar(url: str) -> bool:
    todo_ok = True
    with psycopg.connect(url) as con, con.cursor() as cur:
        for nombre, es_aviso, consulta in CHEQUEOS:
            cur.execute(consulta)
            filas = cur.fetchall()
            if not filas:
                print(f"OK     {nombre}")
                continue
            print(f"{'AVISO' if es_aviso else 'FALLA'}  {nombre}: {len(filas)} filas")
            for fila in filas[:5]:
                print(f"       {fila}")
            todo_ok = todo_ok and es_aviso
    return todo_ok


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("Falta DATABASE_URL.")
    sys.exit(0 if verificar(url) else 1)


if __name__ == "__main__":
    main()
