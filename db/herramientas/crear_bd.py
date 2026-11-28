"""Aplica los scripts de db/sql/ en orden numérico. Idempotente: se puede ejecutar muchas veces.

Uso:  python db/herramientas/crear_bd.py [DATABASE_URL]
Sin argumento usa la variable DATABASE_URL (usuario dueño de la base, p. ej. mandale_admin).

Además:
- Fija la zona horaria de la base en UTC.
- Asigna contraseña (y LOGIN) a los roles si están en el entorno:
  POSTGRES_APP_USER / POSTGRES_APP_PASSWORD  y  POSTGRES_LECTURA_PASSWORD.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from psycopg import sql

CARPETA_SQL = Path(__file__).resolve().parent.parent / "sql"


def scripts() -> list[Path]:
    return sorted(CARPETA_SQL.glob("[0-9][0-9][0-9]_*.sql"))


def asignar_clave(cur, rol: str, clave: str | None) -> None:
    if not clave:
        return
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (rol,))
    if cur.fetchone():
        cur.execute(sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(rol), sql.Literal(clave)))


def crear(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as con, con.cursor() as cur:
        cur.execute("SELECT current_database()")
        base = cur.fetchone()[0]
        cur.execute(sql.SQL("ALTER DATABASE {} SET timezone TO 'UTC'").format(sql.Identifier(base)))
        for script in scripts():
            try:
                cur.execute(script.read_text(encoding="utf-8"))
            except psycopg.Error as e:
                raise SystemExit(f"Error en {script.name}: {e.diag.message_primary or e}") from e
            print(f"OK  {script.name}")
        asignar_clave(cur, os.environ.get("POSTGRES_APP_USER", "mandale_app"), os.environ.get("POSTGRES_APP_PASSWORD"))
        asignar_clave(cur, "mandale_lectura", os.environ.get("POSTGRES_LECTURA_PASSWORD"))
    print(f"Esquema mandale listo en la base {base}.")


def main() -> None:
    url = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("Falta DATABASE_URL (o pásala como argumento).")
    crear(url)


if __name__ == "__main__":
    main()
