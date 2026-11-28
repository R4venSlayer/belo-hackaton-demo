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


# =============================================================================
# Hito 3: operaciones y libro mayor (030_operaciones.sql)
# =============================================================================

TABLAS_HITO_3 = {"operacion", "asiento"}


@pytest.fixture
def base_op(ref):
    """Usuario con cuenta USD, un destinatario y un comercio. Devuelve un dict con los id."""
    conn = ref
    conn.execute("INSERT INTO mandale.categoria VALUES ('envios','Envíos'), ('suscripciones','Suscripciones') "
                 "ON CONFLICT DO NOTHING")
    u = crear_usuario(conn)
    crear_cuenta(conn, u)
    cuenta = conn.execute("SELECT id FROM mandale.cuenta WHERE usuario_id = %s", (u,)).fetchone()[0]
    crear_destinatario(conn, u)
    dest = conn.execute("SELECT id FROM mandale.destinatario WHERE usuario_id = %s", (u,)).fetchone()[0]
    comercio = conn.execute("INSERT INTO mandale.comercio (nombre, categoria, pais, es_suscripcion) "
                            "VALUES ('Música streaming', 'suscripciones', 'AR', true) RETURNING id").fetchone()[0]
    return {"conn": conn, "usuario": u, "cuenta": cuenta, "destinatario": dest, "comercio": comercio}


def crear_operacion(b, **campos):
    """Inserta una operación válida (envío completado) cambiando solo los campos indicados."""
    fila = {
        "usuario_id": b["usuario"], "tipo": "envio", "estado": "completada",
        "monto_origen": "200.50", "moneda_origen": "USD", "monto_usd": "200.50", "comision_usd": "0.50",
        "ruta": "dolar_digital_qr", "destinatario_id": b["destinatario"], "comercio_id": None,
        "categoria": "envios", "clave_idempotencia": str(uuid.uuid4()),
        "fecha": "2026-11-05T15:00:00Z", "completada_en": "2026-11-05T15:00:04Z",
    }
    fila.update(campos)
    columnas = ", ".join(fila)
    marcas = ", ".join(f"%({c})s" for c in fila)
    return b["conn"].execute(f"INSERT INTO mandale.operacion ({columnas}) VALUES ({marcas}) RETURNING id",
                             fila).fetchone()[0]


def test_tablas_del_hito_3_existen(conn):
    tablas = {f[0] for f in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'mandale'")}
    assert TABLAS_HITO_3 <= tablas


def test_operacion_valida_se_acepta(base_op):
    crear_operacion(base_op)


# --- Aceptación del Hito 3 ---------------------------------------------------

def test_envio_sin_destinatario_rechazado(base_op):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_envio"):
        crear_operacion(base_op, destinatario_id=None)


def test_gasto_con_destinatario_rechazado(base_op):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_gasto"):
        crear_operacion(base_op, tipo="gasto", comercio_id=base_op["comercio"], ruta=None,
                        categoria="suscripciones", comision_usd="0")


def test_pausada_sin_disponible_desde_rechazada(base_op):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_pausada"):
        crear_operacion(base_op, estado="pausada", completada_en=None, disponible_desde=None)


def test_clave_de_idempotencia_repetida_rechazada(base_op):
    crear_operacion(base_op, clave_idempotencia="5b6f-clave")
    with pytest.raises(psycopg.errors.UniqueViolation, match="uq_operacion_idempotencia"):
        crear_operacion(base_op, clave_idempotencia="5b6f-clave")


# --- Reglas de coherencia adicionales ----------------------------------------

def test_misma_clave_en_otro_usuario_permitida(base_op):
    crear_operacion(base_op, clave_idempotencia="compartida")
    otro = crear_usuario(base_op["conn"], email="otro@demo.mandale.test")
    crear_operacion(base_op, usuario_id=otro, destinatario_id=None, tipo="ingreso", ruta=None,
                    comision_usd="0", categoria=None, clave_idempotencia="compartida")


def test_gasto_sin_comercio_rechazado(base_op):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_gasto"):
        crear_operacion(base_op, tipo="gasto", destinatario_id=None, ruta=None, comision_usd="0")


@pytest.mark.parametrize("tipo", ["ingreso", "recarga", "conversion"])
def test_sin_contraparte_rechaza_destinatario(base_op, tipo):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_sin_contraparte"):
        crear_operacion(base_op, tipo=tipo, ruta=None, comision_usd="0")


def test_completada_sin_fecha_de_completada_rechazada(base_op):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_completada"):
        crear_operacion(base_op, completada_en=None)


def test_moneda_destino_sin_monto_destino_rechazada(base_op):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_destino"):
        crear_operacion(base_op, moneda_destino="BOB", monto_destino=None)


@pytest.mark.parametrize("campos, restriccion", [
    ({"monto_origen": "0"}, "ck_operacion_montos"),
    ({"monto_usd": "-1"}, "ck_operacion_montos"),
    ({"comision_usd": "-0.01"}, "ck_operacion_montos"),
    ({"tipo": "retiro"}, "ck_operacion_tipo"),
    ({"estado": "aprobada"}, "ck_operacion_estado"),
    ({"ruta": "efectivo"}, "ck_operacion_ruta"),
])
def test_valores_y_montos_invalidos(base_op, campos, restriccion):
    with pytest.raises(psycopg.errors.CheckViolation, match=restriccion):
        crear_operacion(base_op, **campos)


def test_padre_inexistente_rechazado(base_op):
    with pytest.raises(psycopg.errors.ForeignKeyViolation, match="fk_operacion_padre"):
        crear_operacion(base_op, operacion_padre_id=uuid.uuid4())


def test_conversion_hija_de_un_envio(base_op):
    envio = crear_operacion(base_op)
    crear_operacion(base_op, tipo="conversion", destinatario_id=None, ruta=None, comision_usd="0",
                    moneda_origen="ARS", monto_origen="112140", monto_usd="80.10",
                    moneda_destino="USD", monto_destino="80.10", tasa_aplicada="1400",
                    categoria=None, operacion_padre_id=envio)


def test_montos_exactos_con_6_decimales(base_op):
    op = crear_operacion(base_op, monto_origen="0.000001", monto_usd="0.000001")
    assert str(base_op["conn"].execute("SELECT monto_origen FROM mandale.operacion WHERE id = %s",
                                       (op,)).fetchone()[0]) == "0.000001"


# --- Asiento -------------------------------------------------------------------

def crear_asiento(b, operacion_id, monto="201.00"):
    # Positivo: desde el Hito 4 el trigger rechaza dejar la cuenta (que nace en 0) en negativo,
    # y calcula saldo_resultante (el valor enviado aquí se ignora).
    b["conn"].execute("INSERT INTO mandale.asiento (operacion_id, cuenta_id, monto, saldo_resultante) "
                      "VALUES (%s, %s, %s, 0)", (operacion_id, b["cuenta"], monto))


def test_asiento_repetido_para_la_misma_cuenta_rechazado(base_op):
    op = crear_operacion(base_op)
    crear_asiento(base_op, op)
    with pytest.raises(psycopg.errors.UniqueViolation, match="uq_asiento_operacion_cuenta"):
        crear_asiento(base_op, op)


def test_asiento_de_operacion_inexistente_rechazado(base_op):
    with pytest.raises(psycopg.errors.ForeignKeyViolation, match="fk_asiento_operacion"):
        crear_asiento(base_op, uuid.uuid4())


def test_asiento_en_cero_rechazado(base_op):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_asiento_monto"):
        crear_asiento(base_op, crear_operacion(base_op), monto="0")


def test_asiento_id_lo_genera_la_base(base_op):
    op = crear_operacion(base_op)
    with pytest.raises(psycopg.errors.GeneratedAlways):
        base_op["conn"].execute("INSERT INTO mandale.asiento (id, operacion_id, cuenta_id, monto, saldo_resultante) "
                                "VALUES (1, %s, %s, -1, 0)", (op, base_op["cuenta"]))


def test_indices_del_hito_3(conn):
    indices = {f[0]: f[1] for f in conn.execute(
        "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'mandale' "
        "AND tablename IN ('operacion', 'asiento')")}
    assert "(usuario_id, fecha DESC)" in indices["ix_operacion_usuario_fecha"]
    assert "(usuario_id, tipo, fecha)" in indices["ix_operacion_usuario_tipo_fecha"]
    assert "(usuario_id, destinatario_id, fecha)" in indices["ix_operacion_usuario_dest_fecha"]
    assert "WHERE" in indices["ix_operacion_pausadas"] and "'pausada'" in indices["ix_operacion_pausadas"]
    assert "(cuenta_id, creado_en)" in indices["ix_asiento_cuenta_creado"]
    assert "(operacion_id)" in indices["ix_asiento_operacion"]


# =============================================================================
# Hito 5: riesgo y canales (040_riesgo.sql y 050_canales.sql)
# =============================================================================

TABLAS_HITO_5 = {"evaluacion_riesgo", "reporte_fraude", "token_vinculacion", "vinculo_telegram", "notificacion"}


def crear_evaluacion(b, operacion_id=None, **campos):
    from psycopg.types.json import Jsonb
    fila = {
        "operacion_id": operacion_id or crear_operacion(b, estado="pendiente", completada_en=None),
        "puntaje": 85, "nivel": "alto",
        "reglas_cumplidas": Jsonb([{"regla": "R2", "puntos": 25}]),
        "senales_texto": Jsonb(["Agregaste a esta persona hace 4 minutos."]),
        "probabilidad_modelo": "0.8765", "version_reglas": "reglas-v1", "version_modelo": "riesgo.joblib",
        "perfil_snapshot": Jsonb({"promedio_usd": 200, "umbral_p95": 300, "n_envios": 11}),
        "senales_comportamiento": Jsonb({"pego_cuenta": True, "cambios_pestana": 3}),
    }
    fila.update(campos)
    columnas = ", ".join(fila)
    marcas = ", ".join(f"%({c})s" for c in fila)
    return b["conn"].execute(f"INSERT INTO mandale.evaluacion_riesgo ({columnas}) VALUES ({marcas}) RETURNING id",
                             fila).fetchone()[0]


def test_tablas_del_hito_5_existen(conn):
    tablas = {f[0] for f in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'mandale'")}
    assert TABLAS_HITO_5 <= tablas


def test_evaluacion_valida_se_acepta(base_op):
    crear_evaluacion(base_op)


# --- Aceptación del Hito 5 ---------------------------------------------------

@pytest.mark.parametrize("puntaje", [-1, 101])
def test_puntaje_fuera_de_rango_rechazado(base_op, puntaje):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_evaluacion_puntaje"):
        crear_evaluacion(base_op, puntaje=puntaje)


def crear_vinculo(conn, usuario_id, chat_id, activo=True):
    conn.execute("INSERT INTO mandale.vinculo_telegram (usuario_id, chat_id, activo, vinculado_en, desvinculado_en) "
                 "VALUES (%s, %s, %s, '2026-11-27T19:06:00Z', %s)",
                 (usuario_id, chat_id, activo, None if activo else "2026-11-27T20:00:00Z"))


def test_dos_vinculos_activos_con_el_mismo_chat_rechazados(base_op):
    c = base_op["conn"]
    crear_vinculo(c, base_op["usuario"], 123456789)
    otro = crear_usuario(c, email="otro@demo.mandale.test")
    with pytest.raises(psycopg.errors.UniqueViolation, match="uq_vinculo_chat_activo"):
        crear_vinculo(c, otro, 123456789)


# --- Riesgo: integridad adicional ----------------------------------------------

def test_puntaje_en_los_limites_aceptado(base_op):
    op = crear_operacion(base_op, estado="pendiente", completada_en=None)
    crear_evaluacion(base_op, op, puntaje=0, nivel="bajo")
    crear_evaluacion(base_op, op, puntaje=100)  # reevaluar la misma operación está permitido (§7.4)


@pytest.mark.parametrize("campos, restriccion", [
    ({"nivel": "critico"}, "ck_evaluacion_nivel"),
    ({"proposito": "regalo"}, "ck_evaluacion_proposito"),
    ({"decision": "aprobo"}, "ck_evaluacion_decision"),
    ({"probabilidad_modelo": "1.5"}, "ck_evaluacion_probabilidad"),
])
def test_valores_invalidos_de_evaluacion(base_op, campos, restriccion):
    with pytest.raises(psycopg.errors.CheckViolation, match=restriccion):
        crear_evaluacion(base_op, **campos)


def test_json_con_forma_incorrecta_rechazado(base_op):
    from psycopg.types.json import Jsonb
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_evaluacion_json"):
        crear_evaluacion(base_op, reglas_cumplidas=Jsonb({"R2": 25}))  # debe ser una lista


def test_evaluacion_guarda_json_consultable(base_op):
    ev = crear_evaluacion(base_op)
    fila = base_op["conn"].execute(
        "SELECT senales_comportamiento->>'cambios_pestana', probabilidad_modelo FROM mandale.evaluacion_riesgo "
        "WHERE id = %s", (ev,)).fetchone()
    assert fila[0] == "3" and str(fila[1]) == "0.8765"


def test_reporte_de_fraude(base_op):
    c = base_op["conn"]
    op = crear_operacion(base_op)
    c.execute("INSERT INTO mandale.reporte_fraude (operacion_id, origen, tipo_estafa, confirmado) "
              "VALUES (%s, 'sintetico', 'falso_reclutador', true)", (op,))
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_reporte_tipo_estafa"):
        c.execute("INSERT INTO mandale.reporte_fraude (operacion_id, origen, tipo_estafa, confirmado) "
                  "VALUES (%s, 'usuario', 'phishing', false)", (op,))


def test_reporte_con_origen_invalido_rechazado(base_op):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_reporte_origen"):
        base_op["conn"].execute("INSERT INTO mandale.reporte_fraude (operacion_id, origen, confirmado) "
                                "VALUES (%s, 'banco', false)", (crear_operacion(base_op),))


def test_indices_de_riesgo(conn):
    indices = {f[0]: f[1] for f in conn.execute(
        "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'mandale' AND tablename = 'evaluacion_riesgo'")}
    assert "(nivel, creado_en)" in indices["ix_evaluacion_nivel_creado"]


# --- Canales: integridad adicional --------------------------------------------------

def test_mismo_chat_permitido_si_el_anterior_se_desvinculo(base_op):
    c = base_op["conn"]
    crear_vinculo(c, base_op["usuario"], 555, activo=False)
    otro = crear_usuario(c, email="otro@demo.mandale.test")
    crear_vinculo(c, otro, 555)


def test_vinculo_activo_con_fecha_de_desvinculo_rechazado(base_op):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_vinculo_activo"):
        base_op["conn"].execute(
            "INSERT INTO mandale.vinculo_telegram (usuario_id, chat_id, activo, vinculado_en, desvinculado_en) "
            "VALUES (%s, 1, true, now(), now())", (base_op["usuario"],))


def crear_token(conn, usuario_id, token_hash=HASH):
    conn.execute("INSERT INTO mandale.token_vinculacion (usuario_id, token_hash, expira_en) "
                 "VALUES (%s, %s, now() + interval '10 minutes')", (usuario_id, token_hash))


def test_token_repetido_rechazado(base_op):
    crear_token(base_op["conn"], base_op["usuario"])
    with pytest.raises(psycopg.errors.UniqueViolation, match="uq_token_hash"):
        crear_token(base_op["conn"], base_op["usuario"])


def test_token_en_claro_rechazado(base_op):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_token_hash"):
        crear_token(base_op["conn"], base_op["usuario"], token_hash="Q2xhdmVVbmljYQ".ljust(64, "Z"))


def test_token_que_vence_antes_de_crearse_rechazado(base_op):
    with pytest.raises(psycopg.errors.CheckViolation, match="ck_token_vigencia"):
        base_op["conn"].execute("INSERT INTO mandale.token_vinculacion (usuario_id, token_hash, expira_en) "
                                "VALUES (%s, %s, now() - interval '1 minute')", (base_op["usuario"], HASH))


def crear_notificacion(conn, usuario_id, **campos):
    from psycopg.types.json import Jsonb
    fila = {"usuario_id": usuario_id, "canal": "telegram", "tipo": "envio_entregado",
            "payload": Jsonb({"destinatario": "Mamá", "moneda": "BOB"}), "estado": "pendiente"}
    fila.update(campos)
    conn.execute(f"INSERT INTO mandale.notificacion ({', '.join(fila)}) "
                 f"VALUES ({', '.join(f'%({c})s' for c in fila)})", fila)


def test_notificacion_valida_se_acepta(base_op):
    crear_notificacion(base_op["conn"], base_op["usuario"])


@pytest.mark.parametrize("campos, restriccion", [
    ({"estado": "enviada"}, "ck_notificacion_enviada"),
    ({"tipo": "promocion"}, "ck_notificacion_tipo"),
    ({"canal": "sms"}, "ck_notificacion_canal"),
])
def test_notificacion_invalida_rechazada(base_op, campos, restriccion):
    with pytest.raises(psycopg.errors.CheckViolation, match=restriccion):
        crear_notificacion(base_op["conn"], base_op["usuario"], **campos)
