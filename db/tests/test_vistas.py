"""Vistas (Hito 8): tasa vigente, signo de movimientos y perfil por defecto."""
from decimal import Decimal

from test_integridad import destinatario, operacion, usuario


def test_tasa_vigente_es_la_mas_reciente(con):
    assert con.execute("SELECT unidades_por_usd FROM v_tasa_vigente WHERE moneda = 'ARS'").fetchone()[0] == Decimal("1400")
    con.execute("INSERT INTO tasa_cambio (moneda, unidades_por_usd, vigente_desde, fuente) VALUES ('PEN', 99, '2099-01-01', 'prueba')")
    assert con.execute("SELECT unidades_por_usd FROM v_tasa_vigente WHERE moneda = 'PEN'").fetchone()[0] == Decimal("99")


def test_movimiento_de_envio_resta_monto_y_comision(con):
    u = usuario(con)
    o = operacion(con, u, tipo="envio", destinatario_id=destinatario(con, u), monto_usd=100, monto_origen=100, comision_usd=Decimal("0.5"))
    assert con.execute("SELECT monto_usd FROM v_movimiento WHERE id = %s", (o,)).fetchone()[0] == Decimal("-100.5")


def test_perfil_con_menos_de_5_envios_usa_300(con):
    u = usuario(con)
    d = destinatario(con, u)
    operacion(con, u, tipo="envio", destinatario_id=d, monto_usd=50, monto_origen=50)
    n, umbral = con.execute("SELECT n_envios, umbral_p95 FROM v_perfil_envios WHERE usuario_id = %s", (u,)).fetchone()
    assert (n, umbral) == (1, Decimal("300"))
