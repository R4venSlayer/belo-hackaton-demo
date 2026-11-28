#!/usr/bin/env python3
"""Crea o actualiza el esquema "mandale" aplicando db/sql/*.sql en orden numérico.

Uso:
    DATABASE_URL=postgresql://... POSTGRES_DB=mandale python db/herramientas/crear_bd.py

- Fija la zona horaria de la base: ALTER DATABASE <POSTGRES_DB> SET timezone TO 'UTC'
  (PostgreSQL no acepta "ALTER DATABASE CURRENT"; por eso va aquí y no en 000_base.sql).
- Cada script maneja su propia transacción (BEGIN; ... COMMIT;) y es idempotente:
  se puede ejecutar muchas veces sin efectos.
- Si un script falla, termina con código 1 e indica el archivo y el motivo.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import psycopg
from psycopg import sql

CARPETA_SQL = Path(__file__).resolve().parent.parent / "sql"
PATRON = re.compile(r"^(\d+)_.+\.sql$")


class ErrorScript(Exception):
    """Un script SQL falló al aplicarse."""


def scripts(carpeta: Path = CARPETA_SQL) -> list[Path]:
    """Archivos NNN_nombre.sql ordenados por su número."""
    encontrados = [p for p in carpeta.iterdir() if p.is_file() and PATRON.match(p.name)]
    return sorted(encontrados, key=lambda p: int(PATRON.match(p.name).group(1)))


def conectar(conninfo: str) -> psycopg.Connection:
    """Conexión en modo autocommit (los scripts traen su BEGIN/COMMIT) y sesión en UTC."""
    conn = psycopg.connect(conninfo, autocommit=True)
    conn.execute("SET TIME ZONE 'UTC'")
    return conn


def aplicar(conninfo: str, nombre_bd: str, carpeta: Path = CARPETA_SQL) -> list[str]:
    """Fija la zona horaria de la base y aplica todos los scripts. Devuelve los aplicados."""
    aplicados = []
    with conectar(conninfo) as conn:
        conn.execute(sql.SQL("ALTER DATABASE {} SET timezone TO 'UTC'").format(sql.Identifier(nombre_bd)))
        for script in scripts(carpeta):
            try:
                conn.execute(script.read_text(encoding="utf-8"))
            except psycopg.Error as e:
                motivo = (e.diag.message_primary or str(e)).strip()
                raise ErrorScript(f"{script.name}: {motivo}") from e
            aplicados.append(script.name)
    return aplicados


def main() -> int:
    faltan = [v for v in ("DATABASE_URL", "POSTGRES_DB") if not os.environ.get(v)]
    if faltan:
        print(f"crear_bd: faltan variables de entorno: {', '.join(faltan)}", file=sys.stderr)
        return 1
    try:
        aplicados = aplicar(os.environ["DATABASE_URL"], os.environ["POSTGRES_DB"])
    except ErrorScript as e:
        print(f"crear_bd: ERROR en {e}", file=sys.stderr)
        return 1
    except psycopg.OperationalError as e:
        print(f"crear_bd: no se pudo conectar a PostgreSQL: {str(e).strip()}", file=sys.stderr)
        return 1
    print(f"crear_bd: esquema mandale al día ({len(aplicados)} scripts: {', '.join(aplicados)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
