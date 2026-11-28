"""Base de pruebas temporal en el PostgreSQL del docker compose (servicio db).

Usa DATABASE_URL (usuario administrador) para crear mandale_test_<aleatorio>, aplica los
scripts con crear_bd y la borra al terminar la sesión de pytest.
"""
from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "herramientas"))
import crear_bd  # noqa: E402


@pytest.fixture(scope="session")
def url_admin() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.exit("Falta DATABASE_URL (correr con: docker compose --profile pruebas run --rm pruebas_db)", 2)
    return url


@pytest.fixture(scope="session")
def bd_prueba(url_admin):
    """Crea la base temporal, aplica los scripts y devuelve (conninfo, nombre)."""
    nombre = f"mandale_test_{secrets.token_hex(4)}"
    with psycopg.connect(url_admin, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(nombre)))
    conninfo = make_conninfo(url_admin, dbname=nombre)
    try:
        # En el contenedor app, public.auth_user la crea Django con "migrate" antes de crear_bd.py.
        # En la base de pruebas no hay Django: se crea una tabla mínima (db/PLAN.md, Hito 2).
        with psycopg.connect(conninfo, autocommit=True) as c:
            c.execute("CREATE TABLE IF NOT EXISTS public.auth_user (id SERIAL PRIMARY KEY)")
        crear_bd.aplicar(conninfo, nombre)
        yield conninfo, nombre
    finally:
        with psycopg.connect(url_admin, autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(nombre)))


@pytest.fixture
def conn(bd_prueba):
    """Conexión a la base de pruebas, en UTC. Lo que haga la prueba se revierte al final."""
    conninfo, _ = bd_prueba
    with psycopg.connect(conninfo) as c:
        c.execute("SET TIME ZONE 'UTC'")
        yield c
        c.rollback()
