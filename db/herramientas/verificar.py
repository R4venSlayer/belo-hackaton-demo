#!/usr/bin/env python3
"""Chequeos de integridad del esquema "mandale" (db/PLAN.md §8).

Uso:
    DATABASE_ADMIN_URL=postgresql://... python db/herramientas/verificar.py

Cada consulta debe devolver 0 filas. Muestra OK, FALLA o AVISO y las primeras filas problemáticas.
Termina con código 1 si algún chequeo (que no sea aviso) falla.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field

import psycopg

LIMITE = 5


@dataclass
class Chequeo:
    nombre: str
    consulta: str
    es_aviso: bool = False


@dataclass
class Resultado:
    nombre: str
    es_aviso: bool
    filas: list = field(default_factory=list)

    @property
    def estado(self) -> str:
        if not self.filas:
            return "OK"
        return "AVISO" if self.es_aviso else "FALLA"


CHEQUEOS = [
    Chequeo("1. Saldo de la cuenta igual a la suma de sus asientos", """
        SELECT c.id AS cuenta_id, c.saldo, COALESCE(sum(a.monto), 0) AS suma_asientos
        FROM mandale.cuenta c LEFT JOIN mandale.asiento a ON a.cuenta_id = c.id
        GROUP BY c.id, c.saldo
        HAVING c.saldo <> COALESCE(sum(a.monto), 0)"""),
    Chequeo("2. Envíos y gastos completados con asientos", """
        SELECT o.id AS operacion_id, o.tipo
        FROM mandale.operacion o
        WHERE o.estado = 'completada' AND o.tipo IN ('envio', 'gasto')
          AND NOT EXISTS (SELECT 1 FROM mandale.asiento a WHERE a.operacion_id = o.id)"""),
    Chequeo("3. Asientos sin saldo resultante negativo", """
        SELECT id AS asiento_id, cuenta_id FROM mandale.asiento WHERE saldo_resultante < 0"""),
    Chequeo("4. Destinatarios dados de alta antes de su primer envío", """
        SELECT d.id AS destinatario_id, d.fecha_alta, min(o.fecha) AS primer_envio
        FROM mandale.destinatario d JOIN mandale.operacion o
             ON o.destinatario_id = d.id AND o.tipo = 'envio'
        GROUP BY d.id, d.fecha_alta
        HAVING d.fecha_alta > min(o.fecha)"""),
    Chequeo("5. Monedas usadas en operaciones con tasa de cambio", """
        SELECT DISTINCT m.moneda
        FROM (SELECT moneda_origen AS moneda FROM mandale.operacion
              UNION SELECT moneda_destino FROM mandale.operacion WHERE moneda_destino IS NOT NULL) m
        WHERE NOT EXISTS (SELECT 1 FROM mandale.tasa_cambio t WHERE t.moneda = m.moneda)"""),
    Chequeo("6. Pausas vencidas hace más de 24 h", """
        SELECT id AS operacion_id, disponible_desde FROM mandale.operacion
        WHERE estado = 'pausada' AND disponible_desde < now() - interval '24 hours'""", es_aviso=True),
]


def verificar(conn: psycopg.Connection) -> list[Resultado]:
    resultados = []
    for c in CHEQUEOS:
        cur = conn.execute(f"{c.consulta} LIMIT {LIMITE}")
        columnas = [d.name for d in cur.description]
        resultados.append(Resultado(c.nombre, c.es_aviso, [dict(zip(columnas, f)) for f in cur.fetchall()]))
    return resultados


def main() -> int:
    if not os.environ.get("DATABASE_ADMIN_URL"):
        print("verificar: falta la variable de entorno DATABASE_ADMIN_URL", file=sys.stderr)
        return 1
    with psycopg.connect(os.environ["DATABASE_ADMIN_URL"]) as conn:
        conn.execute("SET TIME ZONE 'UTC'")
        resultados = verificar(conn)
    for r in resultados:
        print(f"[{r.estado:<5}] {r.nombre}")
        for fila in r.filas:
            print(f"          {fila}")
    fallas = sum(r.estado == "FALLA" for r in resultados)
    print(f"verificar: {len(resultados) - fallas} de {len(resultados)} chequeos sin fallas")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
