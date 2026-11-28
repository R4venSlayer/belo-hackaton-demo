"""Bases de pruebas temporales en el PostgreSQL del docker compose (servicio db).

Usa DATABASE_ADMIN_URL (usuario administrador) para crear bases mandale_test_<aleatorio>, aplica los
scripts con crear_bd y las borra al terminar la sesión de pytest.

- bd_prueba:   esquema completo y datos de referencia; las pruebas insertan sus propios datos.
- bd_semilla:  base aparte con ml/data/semilla cargada con cargar_csv.py (Hito 7). Se salta si no
               hay semilla (SEMILLA_PATH).
"""
from __future__ import annotations

import contextlib
import os
import secrets
import sys
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "herramientas"))
import cargar_csv  # noqa: E402
import crear_bd  # noqa: E402


@pytest.fixture(scope="session")
def url_admin() -> str:
    url = os.environ.get("DATABASE_ADMIN_URL")
    if not url:
        pytest.exit("Falta DATABASE_ADMIN_URL (correr con: docker compose --profile pruebas run --rm pruebas_db)", 2)
    return url


@contextlib.contextmanager
def base_temporal(url_admin: str):
    """Crea una base con el esquema aplicado y la borra al salir. Entrega (conninfo, nombre)."""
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


@pytest.fixture(scope="session")
def bd_prueba(url_admin):
    with base_temporal(url_admin) as bd:
        yield bd


@pytest.fixture
def conn(bd_prueba):
    """Conexión a la base de pruebas, en UTC. Lo que haga la prueba se revierte al final."""
    conninfo, _ = bd_prueba
    with psycopg.connect(conninfo) as c:
        c.execute("SET TIME ZONE 'UTC'")
        yield c
        c.rollback()


@pytest.fixture(scope="session")
def carpeta_semilla() -> Path:
    carpeta = os.environ.get("SEMILLA_PATH")
    if not carpeta or not (Path(carpeta) / "usuario.csv").exists():
        pytest.skip("falta semilla")
    return Path(carpeta)


@pytest.fixture(scope="session")
def bd_semilla(url_admin, carpeta_semilla):
    """Base aparte con la semilla de Valeria cargada. Entrega (conninfo, nombre, resumen_de_carga)."""
    with base_temporal(url_admin) as (conninfo, nombre):
        resumen = cargar_csv.cargar(conninfo, carpeta_semilla)
        yield conninfo, nombre, resumen


@pytest.fixture(scope="session")
def bd_completo(url_admin, tmp_path_factory):
    """Base aparte con el set completo (Valeria + 300 usuarios), generado al vuelo con
    ml/generar_datos.py --semilla 42 y cargado con cargar_csv.py. Se usa para los EXPLAIN."""
    import subprocess

    generador = Path("/ml/generar_datos.py")
    if not generador.exists():
        pytest.skip("falta ml/generar_datos.py (montaje del servicio pruebas_db)")
    salida = tmp_path_factory.mktemp("datos")
    subprocess.run([sys.executable, str(generador), "--modo", "completo", "--usuarios", "300",
                    "--semilla", "42", "--salida", str(salida)], check=True, capture_output=True)
    with base_temporal(url_admin) as (conninfo, nombre):
        cargar_csv.cargar(conninfo, salida / "completo")
        with psycopg.connect(conninfo, autocommit=True) as c:
            c.execute("ANALYZE")
        yield conninfo, nombre


@pytest.fixture
def conn_semilla(bd_semilla):
    """Conexión de solo consulta a la base con la semilla (se revierte al final)."""
    with psycopg.connect(bd_semilla[0]) as c:
        c.execute("SET TIME ZONE 'UTC'")
        yield c
        c.rollback()
