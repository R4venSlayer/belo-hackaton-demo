"""Carga los CSV del generador (docs/modelo_datos.md §6) en el esquema mandale con COPY.

Uso:  python db/herramientas/cargar_csv.py <carpeta_csv> [DATABASE_URL]
Sin segundo argumento usa la variable DATABASE_URL.

- Todo en una transacción: si algo falla no se carga nada y se informa el archivo y el motivo.
- Idempotente: cada archivo se copia a una tabla temporal y se inserta solo lo que no existe
  (por id o, en tasa_cambio y asiento, por sus claves naturales).
- Asientos: las cuentas entran con saldo 0 y el trigger fn_aplicar_asiento acumula el saldo
  insertando en el orden del CSV (cronológico). Los asientos ya cargados se filtran ANTES de
  insertar, porque el trigger corre antes de detectar un conflicto y duplicaría el saldo.
"""
from __future__ import annotations

import csv
import os
import sys
from pathlib import Path

import psycopg
from psycopg import sql

# (tabla, clave para no duplicar). Orden de dependencias.
TABLAS = [
    ("moneda", ["codigo"]),
    ("pais", ["codigo"]),
    ("categoria", ["codigo"]),
    ("comercio", ["id"]),
    ("tasa_cambio", ["moneda", "vigente_desde"]),
    ("usuario", ["id"]),
    ("cuenta", ["id"]),
    ("dispositivo", ["id"]),
    ("destinatario", ["id"]),
    ("operacion", ["id"]),
    ("asiento", ["operacion_id", "cuenta_id"]),
    ("reporte_fraude", ["id"]),
]


class ErrorCarga(Exception):
    pass


def columnas_csv(archivo: Path) -> list[str]:
    with archivo.open(encoding="utf-8", newline="") as f:
        return next(csv.reader(f))


def cargar_tabla(cur, carpeta: Path, tabla: str, clave: list[str]) -> int:
    archivo = carpeta / f"{tabla}.csv"
    if not archivo.exists():
        return 0
    cols = columnas_csv(archivo)
    tmp = f"tmp_{tabla}"
    lista = sql.SQL(", ").join(map(sql.Identifier, cols))
    cur.execute(sql.SQL("CREATE TEMP TABLE {} ON COMMIT DROP AS SELECT {} FROM mandale.{} WITH NO DATA")
                .format(sql.Identifier(tmp), lista, sql.Identifier(tabla)))
    cur.execute(sql.SQL("ALTER TABLE {} ADD COLUMN _fila BIGINT GENERATED ALWAYS AS IDENTITY").format(sql.Identifier(tmp)))
    try:
        with archivo.open("rb") as f, cur.copy(
            sql.SQL("COPY {} ({}) FROM STDIN WITH (FORMAT csv, HEADER true)").format(sql.Identifier(tmp), lista)
        ) as copia:
            while bloque := f.read(1 << 16):
                copia.write(bloque)
    except psycopg.Error as e:
        raise ErrorCarga(f"{archivo.name}: {e.diag.message_primary} ({e.diag.context or ''})".strip()) from e

    if tabla == "usuario":
        # Recupera el correo del CSV en perfiles migrados desde la versión sin correo.
        cur.execute("""UPDATE mandale.usuario u SET email = t.email FROM tmp_usuario t
                       WHERE u.id = t.id AND u.email = 'usuario-' || u.id::text || '@ejemplo.test'""")
    existe = sql.SQL(" AND ").join(
        sql.SQL("x.{c} = t.{c}").format(c=sql.Identifier(c)) for c in clave
    )
    consulta = sql.SQL(
        "INSERT INTO mandale.{tabla} ({cols}) SELECT {cols} FROM {tmp} t "
        "WHERE NOT EXISTS (SELECT 1 FROM mandale.{tabla} x WHERE {existe}) ORDER BY t._fila"
    ).format(tabla=sql.Identifier(tabla), cols=lista, tmp=sql.Identifier(tmp), existe=existe)
    try:
        cur.execute(consulta)
    except psycopg.Error as e:
        detalle = e.diag.message_detail or ""
        raise ErrorCarga(f"{archivo.name}: {e.diag.message_primary}. {detalle}".strip()) from e
    return cur.rowcount


def cargar(carpeta: Path, url: str) -> dict[str, int]:
    if not carpeta.is_dir():
        raise ErrorCarga(f"No existe la carpeta {carpeta}")
    resultado = {}
    with psycopg.connect(url) as con:  # una sola transacción
        with con.cursor() as cur:
            cur.execute("SET search_path = mandale, public")
            cur.execute("SET TIME ZONE 'UTC'")
            for tabla, clave in TABLAS:
                resultado[tabla] = cargar_tabla(cur, carpeta, tabla, clave)
    return resultado


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("Uso: cargar_csv.py <carpeta_csv> [DATABASE_URL]")
    url = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("Falta DATABASE_URL.")
    try:
        r = cargar(Path(sys.argv[1]), url)
    except ErrorCarga as e:
        raise SystemExit(f"No se cargó nada. Error en {e}")
    print("Carga completa (filas nuevas): " + ", ".join(f"{t} {n}" for t, n in r.items()))


if __name__ == "__main__":
    main()
