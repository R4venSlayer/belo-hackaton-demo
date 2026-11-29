"""Hito 8: vistas (070_vistas.sql) y consultas con nombre (consultas/consultas.sql).

Reglas de cálculo con datos armados a mano (se revierten al final de cada prueba) y uso de índices
con el set completo. Las cifras de Valeria están en test_semilla_valeria.py.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

import consultas
from test_integridad import base_op, crear_operacion, crear_usuario, ref  # noqa: F401

VISTAS = {"v_movimiento", "v_resumen_mensual", "v_gasto_por_categoria", "v_por_destinatario",
          "v_cobro_duplicado", "v_tasa_vigente", "v_saldo", "v_perfil_envios"}
CONSULTAS = {"resumen_mes", "movimientos", "gasto_por_categoria", "por_destinatario", "saldos",
             "cobros_duplicados", "perfil_envios", "total_a_destinatario_24h", "destinatario_es_conocido",
             "dispositivo_es_conocido", "conversiones_a_usd"}
Q = consultas.cargar()


def test_las_8_vistas_existen(conn):
    vistas = {f[0] for f in conn.execute(
        "SELECT table_name FROM information_schema.views WHERE table_schema = 'mandale'")}
    assert VISTAS <= vistas


def test_las_11_consultas_minimas_existen():
    assert CONSULTAS <= set(Q)


def test_vistas_sin_columnas_float(conn):
    flotantes = conn.execute(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'mandale' "
        "AND table_name LIKE 'v\\_%%' AND data_type IN ('real', 'double precision')").fetchall()
    assert flotantes == []


# --- Datos armados: un mes con de todo ----------------------------------------------

def gasto(b, monto, fecha, comercio=None, **extra):
    return crear_operacion(b, tipo="gasto", destinatario_id=None, comercio_id=comercio or b["comercio"],
                           ruta=None, comision_usd="0", categoria=None, monto_origen=monto, monto_usd=monto,
                           fecha=fecha, completada_en=fecha, **extra)


def ingreso(b, monto, fecha):
    return crear_operacion(b, tipo="ingreso", destinatario_id=None, ruta=None, comision_usd="0",
                           categoria="ingresos", monto_origen=monto, monto_usd=monto, fecha=fecha, completada_en=fecha)


@pytest.fixture
def mes(base_op):
    b = base_op
    ingreso(b, "1200", "2026-11-10T14:00:00Z")
    crear_operacion(b, fecha="2026-11-05T15:00:00Z")                         # envío 200.50 + 0.50 comisión
    crear_operacion(b, estado="pendiente", completada_en=None)               # no cuenta
    gasto(b, "11.99", "2026-11-12T11:00:00Z")                               # suscripción
    gasto(b, "11.99", "2026-11-12T11:02:00Z")                               # duplicado
    gasto(b, "11.99", "2026-10-12T11:00:00Z")                               # otro mes: no es duplicado
    crear_operacion(b, tipo="recarga", destinatario_id=None, ruta=None, comision_usd="0", categoria=None,
                    monto_origen="5000", monto_usd="4", fecha="2026-11-02T10:00:00Z", completada_en="2026-11-02T10:00:00Z")
    # 30 nov 23:30 en Colombia = 1 dic en UTC: cuenta en diciembre
    ingreso(b, "50", "2026-11-30T23:30:00-05:00")
    return b


def test_resumen_mensual(mes):
    fila = mes["conn"].execute(Q["resumen_mes"], {"usuario_id": mes["usuario"], "mes": "2026-11-01"}).fetchone()
    assert fila[1:] == (Decimal("1200"), 1, Decimal("200.50"), 1, Decimal("23.98"), 2, Decimal("0.50"))


def test_resumen_de_un_mes_vacio_devuelve_ceros(mes):
    fila = mes["conn"].execute(Q["resumen_mes"], {"usuario_id": mes["usuario"], "mes": "2025-01-01"}).fetchone()
    assert fila[1:] == (0, 0, 0, 0, 0, 0, 0)


def test_mes_en_utc(mes):
    dic = mes["conn"].execute(Q["resumen_mes"], {"usuario_id": mes["usuario"], "mes": "2026-12-01"}).fetchone()
    assert dic[1:3] == (Decimal("50"), 1)


def test_movimientos_con_signo_y_comision(mes):
    filas = mes["conn"].execute(Q["movimientos"], {"usuario_id": mes["usuario"], "categoria": None, "limite": 20}).fetchall()
    por_tipo = {}
    for f in filas:
        por_tipo.setdefault(f[2], []).append(f)
    envio = por_tipo["envio"][0]
    assert (envio[7], envio[8], envio[9]) == (Decimal("-201.00"), "USD", Decimal("-201.00"))  # incluye comisión
    assert envio[6] == "Mamá"                                    # contraparte
    assert all(f[7] > 0 for f in por_tipo["ingreso"] + por_tipo["recarga"])
    assert [f[3] for f in filas].count("pendiente") == 0         # solo completadas
    assert [f[1] for f in filas] == sorted((f[1] for f in filas), reverse=True)


def test_alerta_solo_en_el_cobro_repetido(mes):
    filas = mes["conn"].execute(Q["movimientos"], {"usuario_id": mes["usuario"], "categoria": "suscripciones",
                                                  "limite": 20}).fetchall()
    alertas = sorted((f[1].isoformat(), f[10]) for f in filas)
    assert alertas == [("2026-10-12T11:00:00+00:00", None), ("2026-11-12T11:00:00+00:00", None),
                       ("2026-11-12T11:02:00+00:00", "cobro_duplicado")]


def test_cobros_duplicados(mes):
    filas = mes["conn"].execute(Q["cobros_duplicados"], {"usuario_id": mes["usuario"], "mes": "2026-11-01"}).fetchall()
    # columnas: comercio_id, comercio, mes, monto, moneda, veces, operaciones
    assert [(f[1], f[3], f[4], f[5]) for f in filas] == [("Música streaming", Decimal("11.99"), "USD", 2)]
    assert len(filas[0][6]) == 2


def test_gasto_por_categoria_sin_comision_ni_recargas(mes):
    filas = dict(mes["conn"].execute(Q["gasto_por_categoria"], {"usuario_id": mes["usuario"], "mes": "2026-11-01"}).fetchall())
    assert filas == {"envios": Decimal("200.50"), "suscripciones": Decimal("23.98")}


def test_conversion_es_una_fila_en_la_moneda_de_destino(mes):
    c = mes["conn"]
    crear_operacion(mes, tipo="conversion", destinatario_id=None, ruta=None, comision_usd="0", categoria="conversiones",
                    moneda_origen="ARS", monto_origen="112140", monto_usd="80.10", moneda_destino="USD",
                    monto_destino="80.10", tasa_aplicada="1400", descripcion="Conversión ARS → USD")
    fila = [f for f in c.execute(Q["movimientos"], {"usuario_id": mes["usuario"], "categoria": "conversiones",
                                                    "limite": 5}).fetchall()][0]
    assert (fila[5], fila[8], fila[9]) == ("Conversión ARS → USD", "USD", Decimal("80.10"))


def test_por_destinatario_busca_sin_mayusculas_y_por_comienzo(mes):
    c, u = mes["conn"], mes["usuario"]
    for buscado in ("mamá", "MAM", str(mes["destinatario"])):
        filas = c.execute(Q["por_destinatario"], {"usuario_id": u, "anio": 2026, "destinatario": buscado}).fetchall()
        assert [(f[1], f[2], f[3], f[4]) for f in filas] == [("Mamá", Decimal("200.50"), 1, Decimal("0.50"))]
    assert c.execute(Q["por_destinatario"], {"usuario_id": u, "anio": 2026, "destinatario": "Carlos"}).fetchall() == []


def test_otro_usuario_no_ve_nada(mes):
    otro = crear_usuario(mes["conn"], email="otro@demo.mandale.test")
    assert mes["conn"].execute(Q["movimientos"], {"usuario_id": otro, "categoria": None, "limite": 20}).fetchall() == []


# --- Último mes con movimientos (backend/PLAN.md, A2) ----------------------------------------

def test_ultimo_mes_con_movimientos_de_valeria_es_noviembre(conn_semilla):
    from datetime import date
    fila = conn_semilla.execute(Q["ultimo_mes_con_movimientos"],
                                {"usuario_id": "00000000-0000-4000-8000-00000000a1e1"}).fetchone()
    assert fila == (date(2026, 11, 1),)


def test_ultimo_mes_sin_operaciones_completadas_es_null(base_op):
    otro = crear_usuario(base_op["conn"], email="sin-operaciones@demo.mandale.test")
    assert base_op["conn"].execute(Q["ultimo_mes_con_movimientos"], {"usuario_id": otro}).fetchone() == (None,)


def test_ultimo_mes_ignora_pendientes_y_usa_utc(base_op):
    from datetime import date
    crear_operacion(base_op, fecha="2026-11-05T15:00:00Z")
    # 1-12 a las 02:00 UTC es todavía 30-11 en Buenos Aires: cuenta como diciembre (UTC)
    crear_operacion(base_op, fecha="2026-12-01T02:00:00Z", completada_en="2026-12-01T02:00:04Z")
    crear_operacion(base_op, estado="pendiente", completada_en=None, fecha="2027-01-10T15:00:00Z")
    assert base_op["conn"].execute(Q["ultimo_mes_con_movimientos"],
                                   {"usuario_id": base_op["usuario"]}).fetchone() == (date(2026, 12, 1),)


# --- Tasas, saldos y perfil ---------------------------------------------------------------

def test_tasa_vigente_es_la_mas_reciente(conn):
    conn.execute("INSERT INTO mandale.tasa_cambio (moneda, unidades_por_usd, vigente_desde, fuente) VALUES "
                 "('ARS', 1300, '2026-11-29T00:00:00Z', 'simulada'), ('ARS', 1400, '2026-11-30T00:00:00Z', 'simulada')")
    assert conn.execute("SELECT unidades_por_usd FROM mandale.v_tasa_vigente WHERE moneda = 'ARS'").fetchone()[0] == Decimal("1400")


def test_saldos_en_usd(base_op):
    c = base_op["conn"]
    c.execute("INSERT INTO mandale.tasa_cambio (moneda, unidades_por_usd, vigente_desde, fuente) VALUES "
              "('USD', 1, '2026-11-30T00:00:00Z', 'simulada'), ('ARS', 1400, '2026-11-30T00:00:00Z', 'simulada')")
    c.execute("INSERT INTO mandale.cuenta (usuario_id, moneda, tipo) VALUES (%s, 'ARS', 'principal')", (base_op["usuario"],))
    ars = c.execute("SELECT id FROM mandale.cuenta WHERE usuario_id = %s AND moneda = 'ARS'", (base_op["usuario"],)).fetchone()[0]
    op = ingreso(base_op, "1629400", "2026-11-01T00:00:00Z")
    c.execute("INSERT INTO mandale.asiento (operacion_id, cuenta_id, monto) VALUES (%s, %s, 1629400)", (op, ars))
    filas = {f[0]: f[4] for f in c.execute(Q["saldos"], {"usuario_id": base_op["usuario"]})}
    assert filas == {"USD": Decimal("0"), "ARS": Decimal("1163.857143")}


def test_perfil_con_menos_de_5_envios_usa_300(base_op):
    crear_operacion(base_op)
    fila = base_op["conn"].execute(Q["perfil_envios"], {"usuario_id": base_op["usuario"]}).fetchone()
    assert fila[:3] == (1, Decimal("200.500000"), Decimal("300"))
    assert fila[3] == ["BO"]


def test_perfil_percentil_95_exacto(base_op):
    for monto in ("100", "100", "100", "100", "100", "100", "100", "100", "100", "1100"):
        crear_operacion(base_op, monto_origen=monto, monto_usd=monto)
    n, promedio, umbral, _ = base_op["conn"].execute(Q["perfil_envios"], {"usuario_id": base_op["usuario"]}).fetchone()
    # percentile_cont(0.95) sobre 9×100 y 1×1100: 100 + 0.55×1000 = 650
    assert (n, promedio, umbral) == (10, Decimal("200.000000"), Decimal("650.000000"))
    assert isinstance(umbral, Decimal)


def test_perfil_de_quien_no_ha_enviado(base_op):
    assert base_op["conn"].execute(Q["perfil_envios"], {"usuario_id": base_op["usuario"]}).fetchone() == (
        0, None, Decimal("300"), [])


def test_total_a_destinatario_24h_incluye_pendientes(base_op):
    from datetime import datetime, timezone
    ahora = datetime.now(timezone.utc).isoformat()
    crear_operacion(base_op, fecha=ahora, completada_en=ahora)
    crear_operacion(base_op, estado="pendiente", completada_en=None, fecha=ahora, monto_origen="100", monto_usd="100")
    crear_operacion(base_op, estado="cancelada", completada_en=None, fecha=ahora)  # no cuenta
    crear_operacion(base_op, fecha="2026-01-01T00:00:00Z")                         # hace más de 24 h
    total = base_op["conn"].execute(Q["total_a_destinatario_24h"], {
        "usuario_id": base_op["usuario"], "destinatario_id": base_op["destinatario"]}).fetchone()[0]
    assert total == Decimal("300.50")


def test_destinatario_conocido_solo_con_envio_completado(base_op):
    c, u, d = base_op["conn"], base_op["usuario"], base_op["destinatario"]
    params = {"usuario_id": u, "destinatario_id": d}
    crear_operacion(base_op, estado="cancelada", completada_en=None)
    assert c.execute(Q["destinatario_es_conocido"], params).fetchone()[1] is False
    crear_operacion(base_op)
    assert c.execute(Q["destinatario_es_conocido"], params).fetchone()[1] is True


def test_dispositivo_conocido(base_op):
    c, u = base_op["conn"], base_op["usuario"]
    huella = "b" * 64
    assert c.execute(Q["dispositivo_es_conocido"], {"usuario_id": u, "huella_hash": huella}).fetchone() is None
    c.execute("INSERT INTO mandale.dispositivo (usuario_id, huella_hash, primer_uso, ultimo_uso, confiable) "
              "VALUES (%s, %s, now(), now(), true)", (u, huella))
    assert c.execute(Q["dispositivo_es_conocido"], {"usuario_id": u, "huella_hash": huella}).fetchone()[1] is True


# --- Uso de índices con el set completo (aceptación del Hito 8) -------------------------------

def plan(conn, nombre, params):
    filas = conn.execute("EXPLAIN " + Q[nombre], params).fetchall()
    return "\n".join(f[0] for f in filas)


@pytest.mark.parametrize("nombre, params", [
    ("resumen_mes", {"mes": "2026-11-01"}),
    ("movimientos", {"categoria": None, "limite": 20}),
    ("movimientos", {"categoria": "suscripciones", "limite": 20}),
])
def test_explain_usa_indices_y_no_recorre_operacion(bd_completo, nombre, params):
    import psycopg

    with psycopg.connect(bd_completo[0]) as c:
        assert c.execute("SELECT count(*) FROM mandale.operacion").fetchone()[0] > 40_000
        for usuario in ("00000000-0000-4000-8000-00000000a1e1",
                        c.execute("SELECT id FROM mandale.usuario ORDER BY id OFFSET 150 LIMIT 1").fetchone()[0]):
            texto = plan(c, nombre, {"usuario_id": usuario, **params})
            assert "Seq Scan on operacion" not in texto, texto
            assert "ix_operacion_" in texto, texto
