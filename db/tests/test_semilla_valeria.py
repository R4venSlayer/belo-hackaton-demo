"""Cifras de Valeria = mockups (db/PLAN.md §9), con las consultas de db/consultas/consultas.sql."""
import re
from decimal import Decimal
from pathlib import Path

import pytest

from conftest import DB, VALERIA, cargar_csv, requiere_semilla, SEMILLA, verificar

pytestmark = requiere_semilla


def consultas() -> dict[str, str]:
    texto = (DB / "consultas" / "consultas.sql").read_text(encoding="utf-8")
    partes = re.split(r"^-- name: (\w+)\s*$", texto, flags=re.M)
    return {partes[i]: partes[i + 1].strip().rstrip(";") for i in range(1, len(partes), 2)}


Q = consultas()


def uno(con, nombre, **p):
    return con.execute(Q[nombre], p).fetchone()


def test_resumen_noviembre(con):
    r = uno(con, "resumen_mes", usuario_id=VALERIA, mes="2026-11-01")
    recibido, n_rec, enviado, n_env, gastado, n_gas, comisiones = r
    assert (recibido, n_rec) == (Decimal("2400"), 2)
    assert (enviado, n_env) == (Decimal("400"), 2)
    assert (gastado, n_gas) == (Decimal("610"), 9)
    assert comisiones == Decimal("1")


def test_por_destinatario_mama_2026(con):
    filas = con.execute(Q["por_destinatario"], {"usuario_id": VALERIA, "anio": 2026}).fetchall()
    mama = next(f for f in filas if f[1] == "Mamá")
    assert (mama[2], mama[3], mama[4]) == (Decimal("2200"), 11, Decimal("5.5"))


def test_cobro_duplicado(con):
    filas = con.execute(Q["cobros_duplicados"], {"usuario_id": VALERIA, "mes": "2026-11-01"}).fetchall()
    assert len(filas) == 1
    _, nombre, monto, _, veces = filas[0]
    assert (monto, veces) == (Decimal("11.99"), 2)
    assert "sica" in nombre.lower()  # suscripción de música


def test_saldos(con):
    saldos = {m: s for m, _, s, _ in con.execute(Q["saldos"], {"usuario_id": VALERIA}).fetchall()}
    assert saldos == {"USD": Decimal("1941.50"), "ARS": Decimal("1629400")}


def test_conversiones_a_usd(con):
    guardado, pagado, _ = uno(con, "conversiones_a_usd", usuario_id=VALERIA, moneda_origen="ARS", desde="2026-03-01")
    assert (guardado, pagado) == (Decimal("500"), Decimal("574000"))


def test_movimientos_marcan_cobro_duplicado(con):
    p = {"usuario_id": VALERIA, "categoria": None, "tipo": None, "desde": None, "hasta": None,
         "cursor_fecha": None, "cursor_id": None, "limite": 200}
    filas = con.execute(Q["movimientos"], p).fetchall()
    duplicados = [f for f in filas if f[-1]]
    assert len(duplicados) == 2
    # Paginación por cursor: la segunda página sigue exactamente después de la primera
    pagina1 = con.execute(Q["movimientos"], {**p, "limite": 5}).fetchall()
    pagina2 = con.execute(Q["movimientos"], {**p, "limite": 5, "cursor_fecha": pagina1[-1][1], "cursor_id": pagina1[-1][0]}).fetchall()
    assert [f[0] for f in pagina1 + pagina2] == [f[0] for f in filas[:10]]


def test_alertas_y_serie_tasa(con):
    alertas = con.execute(Q["alertas_cobro_duplicado"], {"usuario_id": VALERIA}).fetchall()
    assert [(str(a[0]), a[2], a[4], len(a[5])) for a in alertas] == [("2026-11-01", Decimal("11.99"), 2, 2)]
    serie = con.execute(Q["serie_tasa"], {"moneda": "ARS", "desde": "2026-03-01"}).fetchall()
    assert serie[0][0] == "2026-03" and serie[-1] == ("2026-11", Decimal("1400"))


def test_perfil_envios(con):
    n, promedio, umbral, paises = uno(con, "perfil_envios", usuario_id=VALERIA)
    assert n == 13 and "BO" in paises
    assert umbral > 0


def test_verificar_pasa(url_base):
    assert verificar.verificar(url_base)


def test_carga_idempotente(url_base, con):
    antes = con.execute("SELECT count(*), sum(saldo) FROM cuenta").fetchone()
    nuevas = cargar_csv.cargar(SEMILLA, url_base)
    assert sum(nuevas.values()) == 0
    assert con.execute("SELECT count(*), sum(saldo) FROM cuenta").fetchone() == antes
