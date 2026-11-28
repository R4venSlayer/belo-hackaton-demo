"""Hito 11: ajustes por decisiones (docs/DECISIONES.md D4 y D7).

- D4: una persona tiene como máximo un chat de Telegram activo.
- D7: preferencia tiene creado_en y actualizado_en; crear_bd.py sigue siendo repetible sobre una
  base creada con la versión anterior del esquema.
"""
import datetime as dt

import psycopg
import pytest

import crear_bd
from conftest import base_temporal
from test_integridad import base_op, crear_usuario, crear_vinculo, ref  # noqa: F401  (fixtures y ayudas)


# --- D4. Un chat activo por persona -------------------------------------------

def test_segundo_vinculo_activo_de_la_misma_persona_rechazado(base_op):
    c = base_op["conn"]
    crear_vinculo(c, base_op["usuario"], 111)
    with pytest.raises(psycopg.errors.UniqueViolation, match="uq_vinculo_usuario_activo"):
        crear_vinculo(c, base_op["usuario"], 222)


def test_vinculos_inactivos_de_la_misma_persona_permitidos(base_op):
    c = base_op["conn"]
    crear_vinculo(c, base_op["usuario"], 111, activo=False)
    crear_vinculo(c, base_op["usuario"], 222, activo=False)
    crear_vinculo(c, base_op["usuario"], 333)


def test_desactivar_y_vincular_otro_chat_en_la_misma_transaccion(base_op):
    """Lo que hará el backend al confirmar un token: primero desactiva, después crea."""
    c, u = base_op["conn"], base_op["usuario"]
    crear_vinculo(c, u, 111)
    c.execute("UPDATE mandale.vinculo_telegram SET activo = false, desvinculado_en = now() "
              "WHERE usuario_id = %s AND activo", (u,))
    crear_vinculo(c, u, 222)
    activos = c.execute("SELECT chat_id FROM mandale.vinculo_telegram WHERE usuario_id = %s AND activo",
                        (u,)).fetchall()
    assert activos == [(222,)]


def test_indice_no_unico_anterior_eliminado(conn):
    indices = {f[0] for f in conn.execute(
        "SELECT indexname FROM pg_indexes WHERE schemaname = 'mandale' AND tablename = 'vinculo_telegram'")}
    assert "uq_vinculo_usuario_activo" in indices
    assert "ix_vinculo_usuario" not in indices


# --- D7. Fechas de auditoría de preferencia -------------------------------------

def test_preferencia_tiene_fechas_de_auditoria_obligatorias(conn):
    columnas = {f[0]: (f[1], f[2]) for f in conn.execute(
        "SELECT column_name, data_type, is_nullable FROM information_schema.columns "
        "WHERE table_schema = 'mandale' AND table_name = 'preferencia'")}
    assert columnas["creado_en"] == ("timestamp with time zone", "NO")
    assert columnas["actualizado_en"] == ("timestamp with time zone", "NO")


def test_preferencia_actualizado_en_lo_pone_el_trigger(ref):
    c = ref
    u = crear_usuario(c)
    antes = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    c.execute("INSERT INTO mandale.preferencia (usuario_id, creado_en, actualizado_en) VALUES (%s, %s, %s)",
              (u, antes, antes))
    c.execute("UPDATE mandale.preferencia SET ocultar_montos_telegram = true WHERE usuario_id = %s", (u,))
    creado, actualizado = c.execute(
        "SELECT creado_en, actualizado_en FROM mandale.preferencia WHERE usuario_id = %s", (u,)).fetchone()
    assert creado == antes
    assert actualizado > antes


def test_crear_bd_repetible_sobre_el_esquema_anterior(url_admin):
    """Una base creada antes del Hito 11 (sin las columnas y con el índice no único) recibe los
    cambios al volver a correr crear_bd.py, sin perder las filas existentes."""
    with base_temporal(url_admin) as (conninfo, nombre):
        with psycopg.connect(conninfo, autocommit=True) as c:
            c.execute("DROP TRIGGER trg_preferencia_actualizado_en ON mandale.preferencia")
            c.execute("ALTER TABLE mandale.preferencia DROP COLUMN creado_en, DROP COLUMN actualizado_en")
            c.execute("DROP INDEX mandale.uq_vinculo_usuario_activo")
            c.execute("CREATE INDEX ix_vinculo_usuario ON mandale.vinculo_telegram (usuario_id) WHERE activo")
            u = crear_usuario(c)
            c.execute("INSERT INTO mandale.preferencia (usuario_id) VALUES (%s)", (u,))

        crear_bd.aplicar(conninfo, nombre)
        crear_bd.aplicar(conninfo, nombre)   # y una vez más, sin efectos

        with psycopg.connect(conninfo) as c:
            fila = c.execute("SELECT creado_en IS NOT NULL, actualizado_en IS NOT NULL "
                             "FROM mandale.preferencia WHERE usuario_id = %s", (u,)).fetchone()
            assert fila == (True, True)
            indices = {f[0] for f in c.execute(
                "SELECT indexname FROM pg_indexes WHERE schemaname = 'mandale' AND tablename = 'vinculo_telegram'")}
            assert "uq_vinculo_usuario_activo" in indices and "ix_vinculo_usuario" not in indices
            disparadores = {f[0] for f in c.execute(
                "SELECT tgname FROM pg_trigger WHERE tgrelid = 'mandale.preferencia'::regclass")}
            assert "trg_preferencia_actualizado_en" in disparadores
