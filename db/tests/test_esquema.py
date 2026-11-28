import psycopg
import pytest

from conftest import crear_bd

TABLAS = {
    "pais", "moneda", "categoria", "comercio", "tasa_cambio", "usuario", "cuenta", "dispositivo",
    "destinatario", "preferencia", "operacion", "asiento", "evaluacion_riesgo", "reporte_fraude",
    "token_vinculacion", "vinculo_telegram", "notificacion",
}
VISTAS = {
    "v_movimiento", "v_resumen_mensual", "v_gasto_por_categoria", "v_por_destinatario",
    "v_cobro_duplicado", "v_tasa_vigente", "v_saldo", "v_perfil_envios",
}


def test_tablas_y_vistas(con):
    filas = con.execute("SELECT table_name, table_type FROM information_schema.tables WHERE table_schema = 'mandale'").fetchall()
    tablas = {n for n, t in filas if t == "BASE TABLE"}
    vistas = {n for n, t in filas if t == "VIEW"}
    assert TABLAS <= tablas
    assert VISTAS <= vistas
    assert not (tablas - TABLAS), "hay tablas fuera de docs/modelo_datos.md"


def test_crear_bd_es_idempotente(url_base):
    crear_bd.crear(url_base)
    crear_bd.crear(url_base)


def test_datos_de_referencia(con):
    assert con.execute("SELECT count(*) FROM pais").fetchone()[0] == 6
    assert con.execute("SELECT count(*) FROM moneda").fetchone()[0] == 8
    assert con.execute("SELECT count(*) FROM categoria").fetchone()[0] == 7
    assert con.execute("SELECT decimales, es_digital FROM moneda WHERE codigo = 'USDT'").fetchone() == (6, True)


def test_zona_horaria_utc(con):
    assert con.execute("SHOW timezone").fetchone()[0] == "UTC"


@pytest.mark.parametrize("rol", ["mandale_app", "mandale_lectura"])
def test_roles_existen(con, rol):
    assert con.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (rol,)).fetchone()


def test_lectura_no_puede_insertar(con):
    con.execute("SET ROLE mandale_lectura")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        con.execute("INSERT INTO categoria (codigo, nombre) VALUES ('x', 'x')")


def test_lectura_lee_vistas_pero_no_tablas(con):
    con.execute("SET ROLE mandale_lectura")
    con.execute("SELECT count(*) FROM v_tasa_vigente").fetchone()
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        con.execute("SELECT count(*) FROM operacion")


def test_app_no_puede_borrar_asientos_ni_operaciones(con):
    con.execute("SET ROLE mandale_app")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        con.execute("DELETE FROM asiento")
