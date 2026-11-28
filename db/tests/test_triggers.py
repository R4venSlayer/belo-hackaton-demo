"""Libro mayor: saldo por trigger, saldo negativo, inmutabilidad y concurrencia (Hito 4)."""
import threading
import uuid
from decimal import Decimal

import psycopg
import pytest

from test_integridad import operacion, usuario


def cuenta(con, u, moneda="USD") -> str:
    return con.execute("INSERT INTO cuenta (usuario_id, moneda) VALUES (%s, %s) RETURNING id", (u, moneda)).fetchone()[0]


def asiento(con, op, c, monto):
    return con.execute(
        "INSERT INTO asiento (operacion_id, cuenta_id, monto) VALUES (%s, %s, %s) RETURNING saldo_resultante", (op, c, monto)
    ).fetchone()[0]


def saldo(con, c):
    return con.execute("SELECT saldo, version FROM cuenta WHERE id = %s", (c,)).fetchone()


def test_el_saldo_sigue_a_los_asientos(con):
    u = usuario(con)
    c = cuenta(con, u)
    assert asiento(con, operacion(con, u), c, Decimal("100")) == Decimal("100")
    assert asiento(con, operacion(con, u), c, Decimal("-30.5")) == Decimal("69.5")
    assert saldo(con, c) == (Decimal("69.5"), 2)


def test_rechaza_saldo_negativo(con):
    u = usuario(con)
    c = cuenta(con, u)
    with pytest.raises(psycopg.errors.RaiseException, match="saldo_insuficiente"):
        asiento(con, operacion(con, u), c, Decimal("-1"))


def test_asiento_inmutable(con):
    u = usuario(con)
    c = cuenta(con, u)
    asiento(con, operacion(con, u), c, Decimal("5"))
    with pytest.raises(psycopg.errors.RaiseException, match="asiento_inmutable"):
        con.execute("UPDATE asiento SET monto = 50 WHERE cuenta_id = %s", (c,))


def test_asiento_no_se_borra(con):
    u = usuario(con)
    c = cuenta(con, u)
    asiento(con, operacion(con, u), c, Decimal("5"))
    with pytest.raises(psycopg.errors.RaiseException, match="asiento_inmutable"):
        con.execute("DELETE FROM asiento WHERE cuenta_id = %s", (c,))


def test_concurrencia_no_deja_saldo_negativo(url_base):
    """Dos débitos simultáneos de 80 sobre un saldo de 100: uno pasa y el otro se rechaza."""
    with psycopg.connect(url_base, autocommit=True) as c0:
        c0.execute("SET search_path = mandale, public")
        u = usuario(c0)
        cta = cuenta(c0, u)
        asiento(c0, operacion(c0, u), cta, Decimal("100"))
        ops = [operacion(c0, u, clave_idempotencia=str(uuid.uuid4())) for _ in range(2)]

    resultados = []
    barrera = threading.Barrier(2)

    def debitar(op):
        with psycopg.connect(url_base) as c:
            c.execute("SET search_path = mandale, public")
            barrera.wait()
            try:
                asiento(c, op, cta, Decimal("-80"))
                c.commit()
                resultados.append("ok")
            except psycopg.errors.RaiseException:
                c.rollback()
                resultados.append("rechazado")

    hilos = [threading.Thread(target=debitar, args=(op,)) for op in ops]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert sorted(resultados) == ["ok", "rechazado"]
    with psycopg.connect(url_base) as c:
        c.execute("SET search_path = mandale, public")
        assert saldo(c, cta)[0] == Decimal("20")
