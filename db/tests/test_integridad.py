"""Restricciones del esquema (hitos 2, 3 y 5)."""
import uuid

import psycopg
import pytest


def usuario(con, segmento="migrante") -> str:
    return con.execute(
        "INSERT INTO usuario (email, nombre, pais_residencia, segmento) VALUES (%s, 'Prueba', 'AR', %s) RETURNING id",
        (f"prueba-{uuid.uuid4().hex[:8]}@ejemplo.test", segmento),
    ).fetchone()[0]


def test_email_en_minusculas_y_unico(con):
    con.execute("INSERT INTO usuario (email, nombre, pais_residencia, segmento) VALUES ('a@x.test', 'A', 'AR', 'migrante')")
    with pytest.raises(psycopg.errors.CheckViolation):
        con.execute("INSERT INTO usuario (email, nombre, pais_residencia, segmento) VALUES ('B@x.test', 'B', 'AR', 'migrante')")


def destinatario(con, u) -> str:
    return con.execute(
        "INSERT INTO destinatario (usuario_id, nombre, pais, moneda, metodo, identificador_enmascarado, identificador_hash) "
        "VALUES (%s, 'Mamá', 'BO', 'BOB', 'billetera', '•••• 1234', repeat('a', 64)) RETURNING id", (u,)
    ).fetchone()[0]


def operacion(con, u, **kw):
    base = dict(usuario_id=u, tipo="ingreso", estado="completada", monto_origen=10, moneda_origen="USD", monto_usd=10,
                clave_idempotencia=str(uuid.uuid4()), completada_en="2026-11-01T00:00:00Z", destinatario_id=None,
                comercio_id=None, disponible_desde=None)
    base.update(kw)
    cols = ", ".join(base)
    vals = ", ".join(f"%({k})s" for k in base)
    return con.execute(f"INSERT INTO operacion ({cols}) VALUES ({vals}) RETURNING id", base).fetchone()[0]


def test_segmento_invalido(con):
    with pytest.raises(psycopg.errors.CheckViolation):
        usuario(con, segmento="estudiante")


def test_cuenta_duplicada(con):
    u = usuario(con)
    con.execute("INSERT INTO cuenta (usuario_id, moneda) VALUES (%s, 'USD')", (u,))
    with pytest.raises(psycopg.errors.UniqueViolation):
        con.execute("INSERT INTO cuenta (usuario_id, moneda) VALUES (%s, 'USD')", (u,))


def test_destinatario_con_usuario_inexistente(con):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        destinatario(con, uuid.uuid4())


def test_envio_sin_destinatario(con):
    with pytest.raises(psycopg.errors.CheckViolation):
        operacion(con, usuario(con), tipo="envio")


def test_gasto_con_destinatario(con):
    u = usuario(con)
    with pytest.raises(psycopg.errors.CheckViolation):
        operacion(con, u, tipo="gasto", destinatario_id=destinatario(con, u))


def test_pausada_sin_disponible_desde(con):
    u = usuario(con)
    with pytest.raises(psycopg.errors.CheckViolation):
        operacion(con, u, tipo="envio", estado="pausada", destinatario_id=destinatario(con, u), completada_en=None)


def test_clave_idempotencia_repetida(con):
    u = usuario(con)
    operacion(con, u, clave_idempotencia="doble-toque")
    with pytest.raises(psycopg.errors.UniqueViolation):
        operacion(con, u, clave_idempotencia="doble-toque")


def test_puntaje_fuera_de_rango(con):
    o = operacion(con, usuario(con))
    with pytest.raises(psycopg.errors.CheckViolation):
        con.execute("INSERT INTO evaluacion_riesgo (operacion_id, puntaje, nivel, version_reglas) VALUES (%s, 101, 'alto', 'reglas-v1')", (o,))


def test_dos_vinculos_activos_con_el_mismo_chat(con):
    con.execute("INSERT INTO vinculo_telegram (usuario_id, chat_id) VALUES (%s, 555)", (usuario(con),))
    with pytest.raises(psycopg.errors.UniqueViolation):
        con.execute("INSERT INTO vinculo_telegram (usuario_id, chat_id) VALUES (%s, 555)", (usuario(con),))
