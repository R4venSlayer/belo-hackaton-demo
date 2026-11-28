"""Hito 2: usuarios y cuentas (020_cuentas.sql).

Cada prueba trabaja dentro de una transacción que se revierte al final (fixture conn).
Los datos de referencia (moneda, pais) se insertan aquí porque 080_datos_referencia.sql
llega en el Hito 6.
"""
from __future__ import annotations

import uuid

import psycopg
import pytest

TABLAS_HITO_2 = {"usuario", "cuenta", "dispositivo", "destinatario", "preferencia"}
HASH = "a" * 64


@pytest.fixture
def ref(conn):
    """Referencia mínima: USD, ARS, BOB, AR y BO."""
    conn.execute("""INSERT INTO mandale.moneda VALUES ('USD','Dólar',2,false), ('ARS','Peso argentino',2,false),
                    ('BOB','Boliviano',2,false) ON CONFLICT DO NOTHING""")
    conn.execute("""INSERT INTO mandale.pais VALUES ('AR','Argentina','ARS',true), ('BO','Bolivia','BOB',true)
                    ON CONFLICT DO NOTHING""")
    return conn


def crear_usuario(conn, email="valeria@demo.mandale.test", segmento="freelancer", auth_user_id=None):
    return conn.execute(
        """INSERT INTO mandale.usuario (email, nombre, pais_residencia, segmento, fecha_registro, estado, auth_user_id)
           VALUES (%s, 'Valeria Rojas', 'AR', %s, '2025-10-15T15:00:00Z', 'activo', %s) RETURNING id""",
        (email, segmento, auth_user_id),
    ).fetchone()[0]


def crear_cuenta(conn, usuario_id, moneda="USD", tipo="principal"):
    conn.execute("INSERT INTO mandale.cuenta (usuario_id, moneda, tipo) VALUES (%s, %s, %s)",
                 (usuario_id, moneda, tipo))


def crear_destinatario(conn, usuario_id, relacion="familia", metodo="billetera"):
    conn.execute(
        """INSERT INTO mandale.destinatario (usuario_id, nombre, pais, moneda, relacion, metodo,
               identificador_enmascarado, identificador_hash, fecha_alta, estado)
           VALUES (%s, 'Mamá', 'BO', 'BOB', %s, %s, '•••• 4567', %s, '2025-12-20T15:00:00Z', 'activo')""",
        (usuario_id, relacion, metodo, HASH),
    )


# --- Aceptación del Hito 2 ---------------------------------------------------

def test_tablas_del_hito_2_existen(conn):
    tablas = {f[0] for f in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'mandale'")}
    assert TABLAS_HITO_2 <= tablas


def test_cuenta_duplicada_rechazada(ref):
    u = crear_usuario(ref)
    crear_cuenta(ref, u, "USD", "principal")
    crear_cuenta(ref, u, "USD", "ahorro")  # otro tipo en la misma moneda sí se permite
    with pytest.raises(psycopg.errors.UniqueViolation, match="uq_cuenta_usuario_moneda_tipo"):
        crear_cuenta(ref, u, "USD", "principal")


def test_segmento_invalido_rechazado(ref):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_usuario_segmento"):
        crear_usuario(ref, segmento="estudiante")


def test_destinatario_con_usuario_inexistente_rechazado(ref):
    with pytest.raises(psycopg.errors.ForeignKeyViolation, match="fk_destinatario_usuario"):
        crear_destinatario(ref, uuid.uuid4())


# --- Integridad adicional ----------------------------------------------------

def test_email_en_mayusculas_rechazado(ref):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_usuario_email_minusculas"):
        crear_usuario(ref, email="Valeria@Demo.mandale.test")


def test_email_repetido_rechazado(ref):
    crear_usuario(ref)
    with pytest.raises(psycopg.errors.UniqueViolation, match="uq_usuario_email"):
        crear_usuario(ref)


def test_auth_user_inexistente_rechazado(ref):
    with pytest.raises(psycopg.errors.ForeignKeyViolation, match="fk_usuario_auth_user"):
        crear_usuario(ref, auth_user_id=999_999)


def test_borrar_auth_user_deja_usuario_sin_acceso(ref):
    auth_id = ref.execute("INSERT INTO public.auth_user DEFAULT VALUES RETURNING id").fetchone()[0]
    u = crear_usuario(ref, auth_user_id=auth_id)
    ref.execute("DELETE FROM public.auth_user WHERE id = %s", (auth_id,))
    assert ref.execute("SELECT auth_user_id FROM mandale.usuario WHERE id = %s", (u,)).fetchone()[0] is None


def test_saldo_negativo_rechazado(ref):
    u = crear_usuario(ref)
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_cuenta_saldo"):
        ref.execute("INSERT INTO mandale.cuenta (usuario_id, moneda, tipo, saldo) VALUES (%s,'USD','principal',-0.01)", (u,))


def test_cuenta_nace_en_cero(ref):
    u = crear_usuario(ref)
    crear_cuenta(ref, u)
    saldo, version = ref.execute("SELECT saldo, version FROM mandale.cuenta WHERE usuario_id = %s", (u,)).fetchone()
    assert (str(saldo), version) == ("0.000000", 0)


def test_dispositivo_repetido_rechazado(ref):
    u = crear_usuario(ref)
    insertar = ("INSERT INTO mandale.dispositivo (usuario_id, huella_hash, primer_uso, ultimo_uso) "
                "VALUES (%s, %s, '2025-10-15T15:00:00Z', '2026-11-27T15:00:00Z')")
    ref.execute(insertar, (u, HASH))
    with pytest.raises(psycopg.errors.UniqueViolation, match="uq_dispositivo_usuario_huella"):
        ref.execute(insertar, (u, HASH))


def test_huella_que_no_es_sha256_rechazada(ref):
    u = crear_usuario(ref)
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_dispositivo_huella"):
        ref.execute("INSERT INTO mandale.dispositivo (usuario_id, huella_hash, primer_uso, ultimo_uso) "
                    "VALUES (%s, %s, now(), now())", (u, "id-crudo-del-navegador".ljust(64, "x")))


@pytest.mark.parametrize("campo, valor, restriccion", [
    ("relacion", "mamá", "ck_destinatario_relacion"),
    ("metodo", "efectivo", "ck_destinatario_metodo"),
])
def test_valores_cerrados_de_destinatario(ref, campo, valor, restriccion):
    u = crear_usuario(ref)
    with pytest.raises(psycopg.errors.CheckViolation, match=restriccion):
        crear_destinatario(ref, u, **{campo: valor})


def test_destinatario_sin_relacion_permitido(ref):
    u = crear_usuario(ref)
    crear_destinatario(ref, u, relacion=None)


def test_indices_de_destinatario(conn):
    indices = {f[0]: f[1] for f in conn.execute(
        "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'mandale' AND tablename = 'destinatario'")}
    assert "(usuario_id, fecha_alta)" in indices["ix_destinatario_usuario_alta"]
    assert "(identificador_hash)" in indices["ix_destinatario_hash"]


def test_preferencia_uno_a_uno_con_valores_por_defecto(ref):
    u = crear_usuario(ref)
    ref.execute("INSERT INTO mandale.preferencia (usuario_id) VALUES (%s)", (u,))
    assert ref.execute("SELECT ocultar_montos_telegram, umbral_alerta_usd, idioma FROM mandale.preferencia "
                       "WHERE usuario_id = %s", (u,)).fetchone() == (False, None, "es")
    with pytest.raises(psycopg.errors.UniqueViolation, match="pk_preferencia"):
        ref.execute("INSERT INTO mandale.preferencia (usuario_id) VALUES (%s)", (u,))
