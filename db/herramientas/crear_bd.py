#!/usr/bin/env python3
"""Crea o actualiza el esquema "mandale" aplicando db/sql/*.sql en orden numérico.

Uso:
    DATABASE_ADMIN_URL=postgresql://... POSTGRES_DB=mandale python db/herramientas/crear_bd.py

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
from psycopg.conninfo import conninfo_to_dict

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


# Rol -> variable de entorno con su contraseña (db/PLAN.md, Hito 9). Sin variable, el rol queda como esté.
CONTRASENAS = {"mandale_app": "POSTGRES_APP_PASSWORD", "mandale_lectura": "POSTGRES_LECTURA_PASSWORD"}


def asignar_contrasenas(conninfo: str, contrasenas: dict[str, str | None]) -> list[str]:
    """ALTER ROLE ... LOGIN PASSWORD para cada rol con contraseña. Devuelve los roles actualizados.

    Nunca imprime ni registra las contraseñas. Si el rol no existe, lo informa como error.
    """
    actualizados = []
    with conectar(conninfo) as conn:
        for rol, contrasena in contrasenas.items():
            if not contrasena:
                continue
            if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (rol,)).fetchone():
                raise ErrorScript(f"asignar contraseñas: no existe el rol {rol}")
            # ALTER ROLE no acepta parámetros: el valor va como literal escapado por psycopg
            conn.execute(sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                sql.Identifier(rol), sql.Literal(contrasena)))
            actualizados.append(rol)
    return actualizados


def main() -> int:
    url = os.environ.get("DATABASE_ADMIN_URL")
    if not url:
        print("crear_bd: falta la variable de entorno DATABASE_ADMIN_URL", file=sys.stderr)
        return 1
    # Nombre de la base: POSTGRES_DB o, si no está, el de la URL
    nombre_bd = os.environ.get("POSTGRES_DB") or conninfo_to_dict(url).get("dbname")
    if not nombre_bd:
        print("crear_bd: falta POSTGRES_DB (o el nombre de la base en DATABASE_ADMIN_URL)", file=sys.stderr)
        return 1
    try:
        aplicados = aplicar(url, nombre_bd)
        roles = asignar_contrasenas(url,
                                    {rol: os.environ.get(var) for rol, var in CONTRASENAS.items()})
    except ErrorScript as e:
        print(f"crear_bd: ERROR en {e}", file=sys.stderr)
        return 1
    except psycopg.OperationalError as e:
        print(f"crear_bd: no se pudo conectar a PostgreSQL: {str(e).strip()}", file=sys.stderr)
        return 1
    print(f"crear_bd: esquema mandale al día ({len(aplicados)} scripts: {', '.join(aplicados)})")
    if roles:
        print(f"crear_bd: contraseñas asignadas desde el entorno: {', '.join(roles)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
