"""Hito 9: roles y permisos (090_permisos.sql y crear_bd.asignar_contrasenas).

Las pruebas usan SET ROLE desde la conexión de administrador: así se verifican los permisos
de cada rol sin necesitar sus contraseñas. Todo se revierte al final de cada prueba.
"""
from __future__ import annotations

import secrets
import uuid

import psycopg
import pytest
from psycopg import sql
from psycopg.types.json import Jsonb

import crear_bd
from test_integridad import base_op, crear_operacion, ref  # noqa: F401

DENEGADO = psycopg.errors.InsufficientPrivilege


def como(conn, rol):
    conn.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(rol)))


def test_roles_existen(conn):
    roles = {f[0] for f in conn.execute(
        "SELECT rolname FROM pg_roles WHERE rolname IN ('mandale_app', 'mandale_lectura')")}
    assert roles == {"mandale_app", "mandale_lectura"}


# --- Aceptación del Hito 9 ---------------------------------------------------

def test_lectura_no_puede_insertar(conn):
    como(conn, "mandale_lectura")
    with pytest.raises(DENEGADO):
        conn.execute("INSERT INTO mandale.categoria VALUES ('prueba', 'Prueba')")


def test_app_no_puede_borrar_asientos(base_op):
    c = base_op["conn"]
    op = crear_operacion(base_op)
    c.execute("INSERT INTO mandale.asiento (operacion_id, cuenta_id, monto) VALUES (%s, %s, 10)",
              (op, base_op["cuenta"]))
    como(c, "mandale_app")
    with pytest.raises(DENEGADO, match="asiento"):
        c.execute("DELETE FROM mandale.asiento")


# --- mandale_lectura: solo vistas ---------------------------------------------------

def test_lectura_lee_las_vistas(conn):
    como(conn, "mandale_lectura")
    for vista in ("v_movimiento", "v_resumen_mensual", "v_saldo", "v_perfil_envios", "v_tasa_vigente"):
        conn.execute(f"SELECT * FROM mandale.{vista} LIMIT 1")


@pytest.mark.parametrize("tabla", ["usuario", "cuenta", "operacion", "asiento", "reporte_fraude"])
def test_lectura_no_lee_tablas(conn, tabla):
    como(conn, "mandale_lectura")
    with pytest.raises(DENEGADO):
        conn.execute(f"SELECT 1 FROM mandale.{tabla} LIMIT 1")


def test_lectura_no_ejecuta_funciones(conn):
    como(conn, "mandale_lectura")
    with pytest.raises(DENEGADO):
        conn.execute("SELECT mandale.fn_registrar_operacion('{}'::jsonb)")


def test_lectura_no_tiene_login_sin_contrasena(conn):
    # crear_bd.py le da LOGIN solo si existe POSTGRES_LECTURA_PASSWORD
    assert conn.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname = 'mandale_lectura'").fetchone()[0] is False


# --- mandale_app: lo que necesita Django, nada más ----------------------------------------

def test_app_no_puede_borrar_operaciones(base_op):
    c = base_op["conn"]
    crear_operacion(base_op)
    como(c, "mandale_app")
    with pytest.raises(DENEGADO, match="operacion"):
        c.execute("DELETE FROM mandale.operacion")


@pytest.mark.parametrize("orden", ["UPDATE mandale.asiento SET monto = 1", "TRUNCATE mandale.asiento",
                                   "TRUNCATE mandale.operacion", "DELETE FROM mandale.usuario",
                                   "DROP TABLE mandale.asiento", "CREATE TABLE mandale.x (id int)"])
def test_app_no_puede_alterar_el_libro_mayor_ni_el_esquema(conn, orden):
    como(conn, "mandale_app")
    with pytest.raises((DENEGADO, psycopg.errors.InsufficientPrivilege)):
        conn.execute(orden)


def test_app_registra_operaciones_con_la_funcion(base_op):
    """Flujo real del backend: lee, registra una operación con asientos y actualiza estados."""
    c = base_op["conn"]
    como(c, "mandale_app")
    datos = {"usuario_id": str(base_op["usuario"]), "tipo": "ingreso", "estado": "completada",
             "monto_origen": "100", "moneda_origen": "USD", "monto_usd": "100",
             "clave_idempotencia": str(uuid.uuid4()), "fecha": "2026-11-05T15:00:00Z",
             "completada_en": "2026-11-05T15:00:00Z"}
    op = c.execute("SELECT mandale.fn_registrar_operacion(%s, %s)", (
        Jsonb(datos), Jsonb([{"cuenta_id": str(base_op["cuenta"]), "monto": "100"}]))).fetchone()[0]
    assert c.execute("SELECT saldo FROM mandale.v_saldo WHERE cuenta_id = %s", (base_op["cuenta"],)).fetchone()[0] == 100
    c.execute("UPDATE mandale.operacion SET descripcion = 'Pago de cliente' WHERE id = %s", (op,))
    c.execute("INSERT INTO mandale.evaluacion_riesgo (operacion_id, puntaje, nivel, reglas_cumplidas, senales_texto, "
              "version_reglas, perfil_snapshot, senales_comportamiento) "
              "VALUES (%s, 0, 'bajo', '[]', '[]', 'reglas-v1', '{}', '{}')", (op,))


def test_app_inserta_tasas_con_id_autoincremental(conn):
    como(conn, "mandale_app")
    conn.execute("INSERT INTO mandale.tasa_cambio (moneda, unidades_por_usd, vigente_desde, fuente) "
                 "VALUES ('ARS', 1500, '2027-01-01T00:00:00Z', 'simulada')")


def test_el_publico_no_ve_el_esquema(conn):
    """Un rol cualquiera (sin permisos otorgados) no puede usar el esquema mandale."""
    rol = f"rol_prueba_{secrets.token_hex(3)}"
    conn.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(rol)))
    como(conn, rol)
    with pytest.raises(DENEGADO):
        conn.execute("SELECT 1 FROM mandale.v_saldo")


def test_permisos_se_restablecen_al_reaplicar(bd_prueba):
    """070 recrea las vistas (pierden permisos) y 090 los vuelve a dar en cada ejecución de crear_bd."""
    conninfo, nombre = bd_prueba
    crear_bd.aplicar(conninfo, nombre)
    with psycopg.connect(conninfo) as c:
        como(c, "mandale_lectura")
        c.execute("SELECT * FROM mandale.v_saldo LIMIT 1")
        c.rollback()


# --- Contraseñas desde el entorno -------------------------------------------------------

def test_asignar_contrasena_da_login(bd_prueba):
    """Con un rol desechable: los roles son globales del servidor y no se tocan los reales."""
    conninfo, _ = bd_prueba
    rol = f"rol_prueba_{secrets.token_hex(3)}"
    with psycopg.connect(conninfo, autocommit=True) as c:
        c.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(rol)))
    try:
        assert crear_bd.asignar_contrasenas(conninfo, {rol: "clave-de-prueba-'con-comillas'", "otro": None}) == [rol]
        with psycopg.connect(conninfo) as c:
            assert c.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname = %s", (rol,)).fetchone()[0] is True
        usuario = psycopg.conninfo.make_conninfo(conninfo, user=rol, password="clave-de-prueba-'con-comillas'")
        with psycopg.connect(usuario) as c:
            assert c.execute("SELECT current_user").fetchone()[0] == rol
    finally:
        with psycopg.connect(conninfo, autocommit=True) as c:
            c.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(rol)))


def test_asignar_contrasena_a_rol_inexistente_falla(bd_prueba):
    with pytest.raises(crear_bd.ErrorScript, match="no existe el rol"):
        crear_bd.asignar_contrasenas(bd_prueba[0], {"rol_que_no_existe": "x"})
