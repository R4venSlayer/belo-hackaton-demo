"""Hito 1: esquema mandale, tablas de referencia y crear_bd.py."""
from __future__ import annotations

import psycopg
import pytest

import crear_bd

TABLAS_HITO_1 = {"pais", "moneda", "categoria", "comercio", "tasa_cambio"}


def columnas(conn, tabla):
    filas = conn.execute(
        """SELECT column_name, data_type, character_maximum_length, numeric_precision,
                  numeric_scale, is_nullable
           FROM information_schema.columns
           WHERE table_schema = 'mandale' AND table_name = %s""",
        (tabla,),
    ).fetchall()
    return {f[0]: f[1:] for f in filas}


def test_esquema_mandale_existe(conn):
    assert conn.execute(
        "SELECT 1 FROM information_schema.schemata WHERE schema_name = 'mandale'"
    ).fetchone()


def test_tablas_del_hito_1_existen(conn):
    tablas = {f[0] for f in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'mandale'"
    )}
    assert TABLAS_HITO_1 <= tablas


def test_zona_horaria_de_la_base_es_utc(bd_prueba):
    conninfo, _ = bd_prueba
    # Conexión nueva sin SET TIME ZONE: debe heredar el valor fijado con ALTER DATABASE
    with psycopg.connect(conninfo) as c:
        assert c.execute("SHOW timezone").fetchone()[0] == "UTC"


def test_tipos_segun_modelo(conn):
    moneda = columnas(conn, "moneda")
    assert moneda["codigo"][:2] == ("character varying", 4)  # admite USDT
    assert columnas(conn, "pais")["moneda_local"][:2] == ("character varying", 4)
    assert columnas(conn, "tasa_cambio")["moneda"][:2] == ("character varying", 4)
    tasa = columnas(conn, "tasa_cambio")
    assert tasa["unidades_por_usd"][0] == "numeric" and tasa["unidades_por_usd"][2:4] == (20, 6)
    assert tasa["vigente_desde"][0] == "timestamp with time zone"
    assert columnas(conn, "comercio")["id"][0] == "uuid"
    assert columnas(conn, "comercio")["pais"][-1] == "YES"  # pais opcional


def test_indice_tasa_vigente(conn):
    definicion = conn.execute(
        "SELECT indexdef FROM pg_indexes WHERE schemaname = 'mandale' AND indexname = 'ix_tasa_cambio_moneda_vigente'"
    ).fetchone()
    assert definicion and "(moneda, vigente_desde DESC)" in definicion[0]


def test_usdt_cabe_y_claves_foraneas(conn):
    conn.execute("INSERT INTO mandale.moneda VALUES ('USDT', 'Tether', 6, true) ON CONFLICT DO NOTHING")
    conn.execute("INSERT INTO mandale.pais VALUES ('ZZ', 'Prueba', 'USDT', true)")
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        conn.execute("INSERT INTO mandale.pais VALUES ('ZY', 'Prueba', 'XXX', true)")


def test_tasa_duplicada_rechazada(conn):
    conn.execute("INSERT INTO mandale.moneda VALUES ('ARS', 'Peso', 2, false) ON CONFLICT DO NOTHING")
    insertar = ("INSERT INTO mandale.tasa_cambio (moneda, unidades_por_usd, vigente_desde, fuente) "
                "VALUES ('ARS', 1400, '2026-11-01T00:00:00Z', 'simulada')")
    conn.execute(insertar)
    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute(insertar)


def test_crear_bd_es_idempotente(bd_prueba):
    conninfo, nombre = bd_prueba
    aplicados = crear_bd.aplicar(conninfo, nombre)  # segunda vez sobre la misma base
    assert aplicados[:2] == ["000_base.sql", "010_referencia.sql"]


def test_crear_bd_informa_el_script_que_falla(bd_prueba, tmp_path):
    conninfo, nombre = bd_prueba
    (tmp_path / "000_ok.sql").write_text("BEGIN; SELECT 1; COMMIT;", encoding="utf-8")
    (tmp_path / "010_roto.sql").write_text("BEGIN; SELECT * FROM tabla_que_no_existe; COMMIT;", encoding="utf-8")
    with pytest.raises(crear_bd.ErrorScript, match=r"010_roto\.sql: .*tabla_que_no_existe"):
        crear_bd.aplicar(conninfo, nombre, carpeta=tmp_path)


def test_scripts_en_orden_numerico(tmp_path):
    for n in ("100_c.sql", "020_b.sql", "000_a.sql", "notas.txt"):
        (tmp_path / n).write_text("", encoding="utf-8")
    assert [p.name for p in crear_bd.scripts(tmp_path)] == ["000_a.sql", "020_b.sql", "100_c.sql"]


# =============================================================================
# Hito 6: datos de referencia (080_datos_referencia.sql)
# =============================================================================

PAISES = {"AR", "BO", "BR", "CL", "CO", "PE"}
MONEDAS = {"USD", "USDT", "ARS", "BOB", "BRL", "CLP", "COP", "PEN"}
CATEGORIAS = {"envios", "arriendo", "servicios", "compras", "suscripciones", "ingresos", "conversiones",
              "credito", "inversiones"}


def conteos(conn):
    return tuple(conn.execute(f"SELECT count(*) FROM mandale.{t}").fetchone()[0]
                 for t in ("pais", "moneda", "categoria"))


def test_6_paises_8_monedas_9_categorias(conn):
    assert conteos(conn) == (6, 8, 9)
    assert {f[0] for f in conn.execute("SELECT codigo FROM mandale.pais")} == PAISES
    assert {f[0] for f in conn.execute("SELECT codigo FROM mandale.moneda")} == MONEDAS
    assert {f[0] for f in conn.execute("SELECT codigo FROM mandale.categoria")} == CATEGORIAS


def test_ejecutar_dos_veces_no_duplica(bd_prueba):
    conninfo, nombre = bd_prueba
    crear_bd.aplicar(conninfo, nombre)
    crear_bd.aplicar(conninfo, nombre)
    with psycopg.connect(conninfo) as c:
        assert conteos(c) == (6, 8, 9)


def test_monedas_del_plan(conn):
    monedas = {f[0]: f[1:] for f in conn.execute("SELECT codigo, decimales, es_digital FROM mandale.moneda")}
    assert monedas["USD"] == (2, False)
    assert monedas["USDT"] == (6, True)  # dólar digital


def test_pesos_chilenos_y_colombianos_sin_decimales(conn):
    """COP y CLP se manejan en pesos enteros, igual que en el backend (apps/envios/dominio/paises.py)."""
    decimales = dict(conn.execute("SELECT codigo, decimales FROM mandale.moneda WHERE codigo IN ('COP', 'CLP')"))
    assert decimales == {"COP": 0, "CLP": 0}


def test_crear_bd_corrige_cop_en_una_base_existente(url_admin):
    """Una base creada con COP = 2 decimales queda en 0 al volver a correr crear_bd.py."""
    from conftest import base_temporal

    with base_temporal(url_admin) as (conninfo, nombre):
        with psycopg.connect(conninfo, autocommit=True) as c:
            c.execute("UPDATE mandale.moneda SET decimales = 2 WHERE codigo = 'COP'")
        crear_bd.aplicar(conninfo, nombre)
        with psycopg.connect(conninfo) as c:
            assert c.execute("SELECT decimales FROM mandale.moneda WHERE codigo = 'COP'").fetchone() == (0,)


def test_cada_pais_usa_su_moneda_local(conn):
    assert dict(conn.execute("SELECT codigo, moneda_local FROM mandale.pais").fetchall()) == {
        "AR": "ARS", "BO": "BOB", "BR": "BRL", "CL": "CLP", "CO": "COP", "PE": "PEN"}


@pytest.mark.parametrize("tabla, consulta", [
    ("pais", "SELECT codigo, nombre, moneda_local, activo::text FROM mandale.pais"),
    ("moneda", "SELECT codigo, nombre, decimales::text, es_digital::text FROM mandale.moneda"),
    ("categoria", "SELECT codigo, nombre FROM mandale.categoria"),
])
def test_coincide_con_los_csv_de_la_semilla(conn, tabla, consulta):
    """Mismos valores que ml/data/semilla: así el Hito 7 (ON CONFLICT DO NOTHING) no deja diferencias."""
    import csv
    import os
    from pathlib import Path

    carpeta = os.environ.get("SEMILLA_PATH")
    if not carpeta or not (Path(carpeta) / f"{tabla}.csv").exists():
        pytest.skip("falta semilla")
    with open(Path(carpeta) / f"{tabla}.csv", encoding="utf-8", newline="") as f:
        esperado = {tuple(fila.values()) for fila in csv.DictReader(f)}
    assert set(conn.execute(consulta).fetchall()) == esperado
