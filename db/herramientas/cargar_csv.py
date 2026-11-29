#!/usr/bin/env python3
"""Carga los CSV del generador (docs/modelo_datos.md §6) en el esquema "mandale".

Uso:
    DATABASE_ADMIN_URL=postgresql://... python db/herramientas/cargar_csv.py ml/data/semilla

- Cada CSV se copia con COPY ... FROM STDIN a una tabla temporal y de ahí se inserta en orden de
  dependencias. Todo va en UNA transacción: si algo falla no queda nada cargado y se informa el
  archivo, la línea y el motivo.
- Idempotente: lo que ya existe no se duplica (por id, o por la clave natural en tasa_cambio y
  asiento). pais, moneda y categoria ya los inserta 080_datos_referencia.sql: aquí se omiten si existen.
- Asientos: las cuentas se cargan con saldo 0 y el trigger fn_aplicar_asiento acumula el saldo al
  insertar los asientos en el orden del archivo (cronológico).
"""
from __future__ import annotations

import csv
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg import sql

# Orden de carga por claves foráneas
ORDEN = ["moneda", "pais", "categoria", "comercio", "tasa_cambio", "usuario", "cuenta",
         "dispositivo", "destinatario", "operacion", "asiento", "reporte_fraude",
         # Crédito e inversiones (docs/modelo_datos.md §3.8 y §3.9); fondo y tarifas vienen de 085
         "perfil_financiero", "valor_cuota", "evaluacion_credito", "oferta_credito", "credito", "cuota",
         "pago_credito"]

# Cómo evitar duplicados en cada tabla
CLAVE = {"tasa_cambio": ("moneda", "vigente_desde"), "asiento": ("operacion_id", "cuenta_id"),
         "moneda": ("codigo",), "pais": ("codigo",), "categoria": ("codigo",),
         "perfil_financiero": ("usuario_id",), "valor_cuota": ("fondo", "fecha"), "pago_credito": ("operacion_id",)}

# Columnas que se fijan al cargar, aunque vengan en el CSV (el saldo lo calcula el trigger)
FIJAS = {"cuenta": {"saldo": "0", "version": "0"}}

PATRON_LINEA = re.compile(r"line (\d+)")


@dataclass
class ErrorCarga(Exception):
    archivo: str
    linea: int | None
    motivo: str

    def __str__(self):
        donde = f"{self.archivo}, línea {self.linea}" if self.linea else self.archivo
        return f"{donde}: {self.motivo}"


def _motivo(e: psycopg.Error) -> str:
    d = e.diag
    partes = [d.message_primary or str(e).strip()]
    if d.message_detail:
        partes.append(d.message_detail)
    return " | ".join(partes)


def _columnas_csv(archivo: Path) -> list[str]:
    with open(archivo, encoding="utf-8-sig", newline="") as f:
        return next(csv.reader(f), [])


def _columnas_tabla(cur, tabla: str) -> set[str]:
    return {f[0] for f in cur.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'mandale' AND table_name = %s",
        (tabla,))}


def _insertar(cur, tabla: str, columnas: list[str], solo_n: int | None = None) -> int:
    """INSERT desde la tabla temporal en el orden del archivo. Devuelve filas insertadas."""
    destino = [c for c in columnas if c not in FIJAS.get(tabla, {})] + list(FIJAS.get(tabla, {}))
    origen = [sql.Identifier(c) for c in columnas if c not in FIJAS.get(tabla, {})]
    origen += [sql.Literal(v) for v in FIJAS.get(tabla, {}).values()]
    filtro = sql.SQL("WHERE n = {}").format(sql.Literal(solo_n)) if solo_n else sql.SQL("WHERE true")

    if tabla == "asiento":
        # No ON CONFLICT: el trigger BEFORE INSERT ya movería el saldo antes de detectar el conflicto.
        # Se excluyen los asientos existentes antes de insertar.
        filtro += sql.SQL(" AND NOT EXISTS (SELECT 1 FROM mandale.asiento a "
                          "WHERE a.operacion_id = t.operacion_id AND a.cuenta_id = t.cuenta_id)")
        conflicto = sql.SQL("")
    else:
        clave = CLAVE.get(tabla, ("id",))
        conflicto = sql.SQL("ON CONFLICT ({}) DO NOTHING").format(sql.SQL(", ").join(map(sql.Identifier, clave)))

    consulta = sql.SQL("INSERT INTO mandale.{tabla} ({destino}) SELECT {origen} FROM {tmp} t {filtro} "
                       "ORDER BY n {conflicto}").format(
        tabla=sql.Identifier(tabla), destino=sql.SQL(", ").join(map(sql.Identifier, destino)),
        origen=sql.SQL(", ").join(origen), tmp=sql.Identifier(f"tmp_{tabla}"),
        filtro=filtro, conflicto=conflicto)
    cur.execute(consulta)
    return cur.rowcount


def _buscar_fila_que_falla(cur, tabla: str, columnas: list[str]) -> tuple[int, str]:
    """Repite la inserción fila por fila (en orden) para encontrar la primera que falla."""
    for (n,) in cur.execute(sql.SQL("SELECT n FROM {} ORDER BY n").format(sql.Identifier(f"tmp_{tabla}"))).fetchall():
        cur.execute("SAVEPOINT fila")
        try:
            _insertar(cur, tabla, columnas, solo_n=n)
            cur.execute("RELEASE SAVEPOINT fila")
        except psycopg.Error as e:
            cur.execute("ROLLBACK TO SAVEPOINT fila")
            return n + 1, _motivo(e)   # +1: la línea 1 es el encabezado
    return 0, "no se pudo identificar la fila"


def _cargar_tabla(cur, carpeta: Path, tabla: str) -> tuple[int, int]:
    archivo = carpeta / f"{tabla}.csv"
    if not archivo.exists():
        raise ErrorCarga(archivo.name, None, "no existe el archivo")

    columnas = _columnas_csv(archivo)
    desconocidas = [c for c in columnas if c not in _columnas_tabla(cur, tabla)]
    if not columnas or desconocidas:
        raise ErrorCarga(archivo.name, 1, f"columnas que no existen en mandale.{tabla}: {desconocidas or 'ninguna'}")

    # Tabla temporal con los mismos tipos y sin restricciones; n = orden de la fila en el archivo
    tmp = sql.Identifier(f"tmp_{tabla}")
    lista = sql.SQL(", ").join(map(sql.Identifier, columnas))
    cur.execute(sql.SQL("CREATE TEMP TABLE {tmp} ON COMMIT DROP AS SELECT {lista} FROM mandale.{tabla} WITH NO DATA")
                .format(tmp=tmp, lista=lista, tabla=sql.Identifier(tabla)))
    cur.execute(sql.SQL("ALTER TABLE {} ADD COLUMN n BIGINT GENERATED ALWAYS AS IDENTITY").format(tmp))

    cur.execute("SAVEPOINT copia")
    try:
        with cur.copy(sql.SQL("COPY {} ({}) FROM STDIN WITH (FORMAT csv, HEADER true)").format(tmp, lista)) as copia:
            with open(archivo, "rb") as f:
                while bloque := f.read(1 << 16):
                    copia.write(bloque)
    except psycopg.Error as e:
        m = PATRON_LINEA.search(e.diag.context or "")
        raise ErrorCarga(archivo.name, int(m.group(1)) if m else None, _motivo(e)) from e
    cur.execute("RELEASE SAVEPOINT copia")
    filas = cur.execute(sql.SQL("SELECT count(*) FROM {}").format(tmp)).fetchone()[0]

    cur.execute("SAVEPOINT insercion")
    try:
        insertadas = _insertar(cur, tabla, columnas)
    except psycopg.Error as e:
        cur.execute("ROLLBACK TO SAVEPOINT insercion")
        linea, motivo = _buscar_fila_que_falla(cur, tabla, columnas)
        raise ErrorCarga(archivo.name, linea or None, motivo or _motivo(e)) from e
    cur.execute("RELEASE SAVEPOINT insercion")
    return filas, insertadas


def cargar(conninfo: str, carpeta: Path | str) -> dict[str, tuple[int, int]]:
    """Carga todos los CSV en una transacción. Devuelve {tabla: (filas_en_csv, insertadas)}."""
    carpeta = Path(carpeta)
    if not carpeta.is_dir():
        raise ErrorCarga(str(carpeta), None, "no es una carpeta")
    resumen = {}
    with psycopg.connect(conninfo) as conn:
        conn.execute("SET TIME ZONE 'UTC'")
        with conn.cursor() as cur:
            try:
                for tabla in ORDEN:
                    resumen[tabla] = _cargar_tabla(cur, carpeta, tabla)
            except ErrorCarga:
                conn.rollback()
                raise
        conn.commit()
    return resumen


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("uso: cargar_csv.py <carpeta_csv>", file=sys.stderr)
        return 1
    if not os.environ.get("DATABASE_ADMIN_URL"):
        print("cargar_csv: falta la variable de entorno DATABASE_ADMIN_URL", file=sys.stderr)
        return 1
    try:
        resumen = cargar(os.environ["DATABASE_ADMIN_URL"], argv[1])
    except ErrorCarga as e:
        print(f"cargar_csv: ERROR en {e}. No se cargó nada.", file=sys.stderr)
        return 1
    except psycopg.OperationalError as e:
        print(f"cargar_csv: no se pudo conectar a PostgreSQL: {str(e).strip()}", file=sys.stderr)
        return 1
    for tabla, (filas, insertadas) in resumen.items():
        print(f"  {tabla:<15} {filas:>7} en el CSV, {insertadas:>7} nuevas")
    print(f"cargar_csv: carga completa desde {argv[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
