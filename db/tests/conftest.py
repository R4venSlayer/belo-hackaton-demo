"""Base de pruebas temporal: mandale_test_<aleatorio> en el PostgreSQL de docker compose.

Requiere DATABASE_URL con un usuario que pueda crear bases (mandale_admin).
Correr desde infra/:
    docker compose run --rm --no-deps --entrypoint sh app -c "pip install --user -q pytest && python -m pytest db/tests -q"
"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

DB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DB / "herramientas"))

import cargar_csv  # noqa: E402
import crear_bd  # noqa: E402
import verificar  # noqa: E402

VALERIA = "00000000-0000-4000-8000-00000000a1e1"


def _carpeta_semilla() -> Path:
    candidatas = [os.environ.get("SEMILLA_PATH"), DB.parent / "ml" / "data" / "semilla"]
    for c in candidatas:
        if c and (Path(c) / "usuario.csv").exists():
            return Path(c)
    return Path("no-existe")


SEMILLA = _carpeta_semilla()


@pytest.fixture(scope="session")
def url_admin() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("Falta DATABASE_URL")
    return url


@pytest.fixture(scope="session")
def url_base(url_admin):
    nombre = f"mandale_test_{uuid.uuid4().hex[:8]}"
    mantenimiento = make_conninfo(url_admin, dbname="postgres")
    with psycopg.connect(mantenimiento, autocommit=True) as con:
        con.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(nombre)))
    url = make_conninfo(url_admin, dbname=nombre)
    try:
        # En la app la crea `migrate`; aquí basta una tabla mínima para la FK usuario.auth_user_id (db/PLAN.md, Hito 2).
        with psycopg.connect(url, autocommit=True) as con:
            con.execute("CREATE TABLE IF NOT EXISTS public.auth_user (id SERIAL PRIMARY KEY)")
        crear_bd.crear(url)
        if SEMILLA.is_dir():
            cargar_csv.cargar(SEMILLA, url)
        yield url
    finally:
        with psycopg.connect(mantenimiento, autocommit=True) as con:
            con.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(nombre)))


@pytest.fixture
def con(url_base):
    """Conexión en una transacción que se deshace al terminar la prueba."""
    with psycopg.connect(url_base) as c:
        c.execute("SET search_path = mandale, public")
        yield c
        c.rollback()


requiere_semilla = pytest.mark.skipif(not SEMILLA.is_dir(), reason="falta semilla")
