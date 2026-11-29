"""Fase C0: esquema, referencia y semilla de crédito e inversiones (docs/PLAN_CREDITO_E_INVERSIONES.md §7)."""
from __future__ import annotations

import json
from decimal import Decimal

import psycopg
import pytest

TABLAS = {"perfil_financiero", "parametro_pais_credito", "tarifa_credito", "evaluacion_credito", "oferta_credito",
          "credito", "cuota", "pago_credito", "fondo", "valor_cuota", "orden_fondo", "posicion_fondo"}
VALERIA = "00000000-0000-4000-8000-00000000a1e1"


def uno(c, consulta, *args):
    return c.execute(consulta, args).fetchone()


# ---------------------------------------------------------------------------
# Esquema y referencia
# ---------------------------------------------------------------------------
def test_tablas_creadas(conn):
    tablas = {f[0] for f in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'mandale'")}
    assert TABLAS <= tablas


def test_tipos_de_operacion_nuevos(conn):
    definicion = uno(conn, "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'ck_operacion_tipo'")[0]
    for tipo in ("desembolso", "pago_credito", "suscripcion", "rescate"):
        assert tipo in definicion


def test_referencia_cargada(conn):
    assert uno(conn, "SELECT count(*) FROM mandale.parametro_pais_credito")[0] == 6
    assert uno(conn, "SELECT count(*) FROM mandale.fondo")[0] == 3
    assert {r[0] for r in conn.execute("SELECT DISTINCT moneda FROM mandale.tarifa_credito")} == {"USD", "ARS", "COP"}
    assert uno(conn, "SELECT count(*) FROM mandale.categoria WHERE codigo IN ('credito', 'inversiones')")[0] == 2


def test_tarifas_cop_respetan_el_tope_de_usura(conn):
    """En CO las comisiones cuentan para la usura: la TEA de cada tarifa en COP queda bajo el tope y sin otorgamiento."""
    tope = uno(conn, "SELECT tope_tea FROM mandale.parametro_pais_credito WHERE pais = 'CO'")[0]
    for tna, otorgamiento in conn.execute(
            "SELECT tna, comision_otorgamiento FROM mandale.tarifa_credito WHERE moneda = 'COP'"):
        assert (1 + tna / 12) ** 12 - 1 < tope
        assert otorgamiento == 0


def test_constructor_requiere_garantia(conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("""INSERT INTO mandale.tarifa_credito (producto, categoria, moneda, tna, comision_otorgamiento,
                        seguro_mensual, monto_min, monto_max, plazo_min_meses, plazo_max_meses, vigente_desde)
                        VALUES ('constructor', 'D', 'USD', 0.1, 0, 0, 10, 100, 3, 6, now())""")


def test_valor_cuota_solo_dias_habiles(conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("INSERT INTO mandale.valor_cuota VALUES ('liquidez_usd', '2026-11-28', 1, 'modelo')")  # sábado


def test_posicion_no_puede_ser_negativa(conn):
    u = uno(conn, """INSERT INTO mandale.usuario (email, nombre, pais_residencia, segmento, fecha_registro, estado)
                     VALUES ('pos@prueba.test', 'Prueba', 'AR', 'familia', now(), 'activo') RETURNING id""")[0]
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("INSERT INTO mandale.posicion_fondo (usuario_id, fondo, cuotapartes) VALUES (%s, 'liquidez_usd', -1)",
                     (u,))


def test_orden_concertada_exige_precio_y_fechas(conn):
    u = uno(conn, """INSERT INTO mandale.usuario (email, nombre, pais_residencia, segmento, fecha_registro, estado)
                     VALUES ('orden@prueba.test', 'Prueba', 'AR', 'familia', now(), 'activo') RETURNING id""")[0]
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("""INSERT INTO mandale.orden_fondo (usuario_id, fondo, tipo, estado, cuotapartes, clave_idempotencia)
                        VALUES (%s, 'renta_fija_usd', 'rescate', 'concertada', 10, 'k1')""", (u,))


def test_perfil_sin_variables_protegidas(conn):
    columnas = {f[0] for f in conn.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'mandale' AND table_name = 'perfil_financiero'")}
    assert not columnas & {"segmento", "nacionalidad", "genero", "edad", "fecha_nacimiento", "pais_origen"}


def test_app_no_borra_creditos(conn):
    for tabla in ("credito", "cuota", "pago_credito", "orden_fondo", "posicion_fondo"):
        assert not uno(conn, "SELECT has_table_privilege('mandale_app', %s, 'DELETE')", f"mandale.{tabla}")[0]
        assert uno(conn, "SELECT has_table_privilege('mandale_app', %s, 'INSERT')", f"mandale.{tabla}")[0]


# ---------------------------------------------------------------------------
# Semilla: personas, crédito de Martín y valores cuota
# ---------------------------------------------------------------------------
def test_personas_con_perfil(conn_semilla):
    filas = dict(conn_semilla.execute(
        """SELECT u.email, p.categoria_asesor || ' ' || p.moneda_ingreso FROM mandale.usuario u
           JOIN mandale.perfil_financiero p ON p.usuario_id = u.id"""))
    assert filas == {"valeria@demo.mandale.test": "B USD", "jorge@demo.mandale.test": "C ARS",
                     "rosa@demo.mandale.test": "D BOB", "martin@demo.mandale.test": "C COP"}


def test_valeria_conserva_sus_saldos(conn_semilla):
    saldos = dict(conn_semilla.execute("SELECT moneda, saldo FROM mandale.cuenta WHERE usuario_id = %s", (VALERIA,)))
    assert saldos == {"USD": Decimal("1941.5"), "ARS": Decimal("1629400")}


def test_credito_de_martin_en_mora(conn_semilla):
    c = conn_semilla.execute(
        """SELECT c.id, c.monto, c.saldo_capital, c.estado, c.moneda, o.estado, o.monto_neto, o.cft, o.tea
           FROM mandale.credito c JOIN mandale.oferta_credito o ON o.id = c.oferta_id
           JOIN mandale.usuario u ON u.id = c.usuario_id WHERE u.email = 'martin@demo.mandale.test'""").fetchone()
    credito, monto, saldo, estado, moneda, estado_oferta, neto, cft, tea = c
    assert (estado, moneda, estado_oferta) == ("en_mora", "COP", "aceptada")
    assert cft > tea  # el CFT suma seguro e impuestos
    estados = [r[0] for r in conn_semilla.execute(
        "SELECT estado FROM mandale.cuota WHERE credito_id = %s ORDER BY numero", (credito,))]
    assert estados == ["pagada", "pagada", "vencida", "pendiente", "pendiente", "pendiente"]
    # saldo de capital = monto − capital de las cuotas pagadas
    pagado = uno(conn_semilla, "SELECT sum(capital) FROM mandale.cuota WHERE credito_id = %s AND estado = 'pagada'",
                 credito)[0]
    assert saldo == monto - pagado
    # el desembolso acreditó el neto en la cuenta COP y cada pago tiene su operación y su asiento
    assert uno(conn_semilla, """SELECT a.monto FROM mandale.credito c JOIN mandale.asiento a
                                ON a.operacion_id = c.operacion_desembolso_id WHERE c.id = %s""", credito)[0] == neto
    pagos = conn_semilla.execute(
        """SELECT p.monto, a.monto, p.imputacion FROM mandale.pago_credito p
           JOIN mandale.asiento a ON a.operacion_id = p.operacion_id WHERE p.credito_id = %s""", (credito,)).fetchall()
    assert len(pagos) == 2 and all(asiento == -monto_pago for monto_pago, asiento, _ in pagos)
    assert all(set(imp) >= {"interes", "capital", "seguro", "iva", "punitorio"} for *_, imp in pagos)


def test_movimientos_de_credito_con_signo(conn_semilla):
    filas = conn_semilla.execute(
        """SELECT v.tipo, v.monto > 0 FROM mandale.v_movimiento v JOIN mandale.usuario u ON u.id = v.usuario_id
           WHERE u.email = 'martin@demo.mandale.test' AND v.tipo IN ('desembolso', 'pago_credito')""").fetchall()
    assert ("desembolso", True) in filas and ("pago_credito", False) in filas


def test_resumen_no_cuenta_el_desembolso_como_recibido(conn_semilla):
    recibido, = uno(conn_semilla, """SELECT r.recibido FROM mandale.v_resumen_mensual r
                                     JOIN mandale.usuario u ON u.id = r.usuario_id
                                     WHERE u.email = 'martin@demo.mandale.test' AND r.mes = '2026-08-01'""")
    ingreso, = uno(conn_semilla, """SELECT sum(o.monto_usd) FROM mandale.operacion o JOIN mandale.usuario u
                                    ON u.id = o.usuario_id WHERE u.email = 'martin@demo.mandale.test'
                                    AND o.tipo = 'ingreso' AND o.fecha >= '2026-08-01' AND o.fecha < '2026-09-01'""")
    assert recibido == ingreso


def test_valores_cuota_un_anio_con_datos_reales(conn_semilla):
    for fondo, n, reales, desde, hasta in conn_semilla.execute(
            """SELECT fondo, count(*), count(*) FILTER (WHERE fuente = 'argentinadatos'), min(fecha), max(fecha)
               FROM mandale.valor_cuota GROUP BY fondo"""):
        assert n >= 250, fondo
        assert reales / n > 0.6, fondo
        assert (hasta - desde).days >= 360, fondo


def test_ningun_saldo_negativo_en_la_semilla(conn_semilla):
    assert uno(conn_semilla, "SELECT count(*) FROM mandale.cuenta WHERE saldo < 0")[0] == 0
    assert uno(conn_semilla, """SELECT count(*) FROM mandale.cuenta c
                                WHERE c.saldo <> (SELECT COALESCE(sum(a.monto), 0) FROM mandale.asiento a
                                                  WHERE a.cuenta_id = c.id)""")[0] == 0


def test_factores_de_la_evaluacion_explicados(conn_semilla):
    factores, puntaje = uno(conn_semilla, "SELECT factores, puntaje FROM mandale.evaluacion_credito")
    assert sum(f["puntos"] for f in factores) == puntaje
    assert all(f["explicacion"] for f in factores)
    assert not any(f["factor"] in ("segmento", "nacionalidad") for f in factores)
    json.dumps(factores)
