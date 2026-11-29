"""Hito 7: carga de CSV (herramientas/cargar_csv.py)."""
from __future__ import annotations

import csv
import shutil
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

import cargar_csv

VALERIA = "00000000-0000-4000-8000-00000000a1e1"
FILAS_SEMILLA = {"moneda": 8, "pais": 6, "categoria": 9, "comercio": 10, "tasa_cambio": 2920, "usuario": 4,
                 "cuenta": 8, "dispositivo": 4, "destinatario": 4, "operacion": 185, "asiento": 206,
                 "reporte_fraude": 0,
                 # Crédito e inversiones: Valeria + Jorge, Rosa y Martín (ml/personas_credito.py)
                 "perfil_financiero": 4, "valor_cuota": 787, "evaluacion_credito": 1, "oferta_credito": 1,
                 "credito": 1, "cuota": 6, "pago_credito": 2}


def test_carga_la_semilla_completa(bd_semilla):
    _, _, resumen = bd_semilla
    assert {t: filas for t, (filas, _) in resumen.items()} == FILAS_SEMILLA
    nuevas = {t: n for t, (_, n) in resumen.items()}
    # pais, moneda y categoria ya los insertó 080_datos_referencia.sql
    assert nuevas == {**FILAS_SEMILLA, "moneda": 0, "pais": 0, "categoria": 0}


def test_segunda_carga_no_duplica_ni_mueve_saldos(bd_semilla, carpeta_semilla, conn_semilla):
    conninfo = bd_semilla[0]
    antes = conn_semilla.execute("SELECT moneda, saldo, version FROM mandale.cuenta ORDER BY moneda").fetchall()
    resumen = cargar_csv.cargar(conninfo, carpeta_semilla)
    assert all(nuevas == 0 for _, nuevas in resumen.values()), resumen
    with psycopg.connect(conninfo) as c:
        assert c.execute("SELECT moneda, saldo, version FROM mandale.cuenta ORDER BY moneda").fetchall() == antes
        assert c.execute("SELECT count(*) FROM mandale.asiento").fetchone()[0] == FILAS_SEMILLA["asiento"]


def test_el_trigger_acumula_el_saldo_en_orden(conn_semilla):
    # El saldo de cada cuenta coincide con la suma de sus asientos y con el último saldo_resultante
    filas = conn_semilla.execute("""
        SELECT c.saldo, sum(a.monto),
               (SELECT saldo_resultante FROM mandale.asiento WHERE cuenta_id = c.id ORDER BY id DESC LIMIT 1),
               c.version, count(a.id)
        FROM mandale.cuenta c JOIN mandale.asiento a ON a.cuenta_id = c.id GROUP BY c.id""").fetchall()
    for saldo, suma, ultimo, version, n in filas:
        assert saldo == suma == ultimo
        assert version == n


def test_usuario_cargado_sin_acceso_a_la_app(conn_semilla):
    # auth_user_id no viene en el CSV: lo asigna cargar_semilla (Django) con DEMO_PASSWORD
    assert conn_semilla.execute("SELECT email, auth_user_id FROM mandale.usuario WHERE id = %s",
                                (VALERIA,)).fetchone() == ("valeria@demo.mandale.test", None)


def test_vacio_en_el_csv_es_null(conn_semilla):
    assert conn_semilla.execute("SELECT count(*) FROM mandale.operacion WHERE ruta = ''").fetchone()[0] == 0
    assert conn_semilla.execute("SELECT count(*) FROM mandale.operacion WHERE ruta IS NULL").fetchone()[0] > 0


# --- Errores: se informa archivo, línea y motivo, y no queda nada cargado ------------------

def copia_modificada(origen: Path, destino: Path, archivo: str, cambio) -> Path:
    """Copia la semilla y aplica cambio(filas) al CSV indicado (filas = lista de dicts)."""
    shutil.copytree(origen, destino)
    ruta = destino / archivo
    with open(ruta, encoding="utf-8", newline="") as f:
        lector = csv.DictReader(f)
        columnas, filas = list(lector.fieldnames), list(lector)
    columnas = cambio(filas) or columnas
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=columnas, lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(filas)
    return destino


def nada_cargado(conninfo):
    with psycopg.connect(conninfo) as c:
        return c.execute("SELECT count(*) FROM mandale.usuario WHERE id = %s", (VALERIA,)).fetchone()[0] == 0


def test_saldo_insuficiente_informa_la_linea(bd_prueba, carpeta_semilla, tmp_path):
    def primer_asiento_negativo(filas):
        filas[0]["monto"] = "-" + filas[0]["monto"]  # la cuenta empieza en 0
    carpeta = copia_modificada(carpeta_semilla, tmp_path / "s", "asiento.csv", primer_asiento_negativo)
    with pytest.raises(cargar_csv.ErrorCarga) as e:
        cargar_csv.cargar(bd_prueba[0], carpeta)
    assert (e.value.archivo, e.value.linea) == ("asiento.csv", 2)
    assert "saldo_insuficiente" in e.value.motivo
    assert nada_cargado(bd_prueba[0])


def test_valor_cerrado_invalido_informa_la_linea(bd_prueba, carpeta_semilla, tmp_path):
    def segmento_invalido(filas):
        filas[0]["segmento"] = "estudiante"
    carpeta = copia_modificada(carpeta_semilla, tmp_path / "s", "usuario.csv", segmento_invalido)
    with pytest.raises(cargar_csv.ErrorCarga) as e:
        cargar_csv.cargar(bd_prueba[0], carpeta)
    assert (e.value.archivo, e.value.linea) == ("usuario.csv", 2)
    assert "ck_usuario_segmento" in e.value.motivo
    assert nada_cargado(bd_prueba[0])


def test_dato_con_formato_invalido_informa_la_linea(bd_prueba, carpeta_semilla, tmp_path):
    def id_que_no_es_uuid(filas):
        filas[3]["id"] = "no-es-un-uuid"
    carpeta = copia_modificada(carpeta_semilla, tmp_path / "s", "comercio.csv", id_que_no_es_uuid)
    with pytest.raises(cargar_csv.ErrorCarga) as e:
        cargar_csv.cargar(bd_prueba[0], carpeta)
    assert (e.value.archivo, e.value.linea) == ("comercio.csv", 5)
    assert "uuid" in e.value.motivo
    assert nada_cargado(bd_prueba[0])


def test_columna_desconocida_rechazada(bd_prueba, carpeta_semilla, tmp_path):
    def columna_extra(filas):
        for f in filas:
            f["contrasena"] = "x"
        return list(filas[0].keys())
    carpeta = copia_modificada(carpeta_semilla, tmp_path / "s", "usuario.csv", columna_extra)
    with pytest.raises(cargar_csv.ErrorCarga, match="contrasena") as e:
        cargar_csv.cargar(bd_prueba[0], carpeta)
    assert (e.value.archivo, e.value.linea) == ("usuario.csv", 1)


def test_archivo_faltante_rechazado(bd_prueba, carpeta_semilla, tmp_path):
    carpeta = tmp_path / "s"
    shutil.copytree(carpeta_semilla, carpeta)
    (carpeta / "dispositivo.csv").unlink()
    with pytest.raises(cargar_csv.ErrorCarga, match="no existe") as e:
        cargar_csv.cargar(bd_prueba[0], carpeta)
    assert e.value.archivo == "dispositivo.csv"
    assert nada_cargado(bd_prueba[0])


def test_linea_de_comandos_devuelve_error(monkeypatch, bd_prueba, tmp_path, capsys):
    monkeypatch.setenv("DATABASE_ADMIN_URL", bd_prueba[0])
    assert cargar_csv.main(["cargar_csv.py", str(tmp_path / "no-existe")]) == 1
    assert "No se cargó nada" in capsys.readouterr().err


def test_cuenta_con_saldo_en_el_csv_se_carga_en_cero(url_admin, carpeta_semilla, tmp_path):
    """El saldo lo calcula el trigger: aunque el CSV traiga un saldo, la cuenta empieza en 0."""
    from conftest import base_temporal

    def saldo_inventado(filas):
        for f in filas:
            f["saldo"] = "1000000.000000"
    carpeta = copia_modificada(carpeta_semilla, tmp_path / "s", "cuenta.csv", saldo_inventado)
    # Base propia: lo cargado no se puede borrar (asientos inmutables)
    with base_temporal(url_admin) as (conninfo, _):
        cargar_csv.cargar(conninfo, carpeta)
        with psycopg.connect(conninfo) as c:
            saldos = dict(c.execute("SELECT moneda, saldo FROM mandale.cuenta WHERE usuario_id = %s",
                                    (VALERIA,)).fetchall())
    assert saldos == {"USD": Decimal("1941.500000"), "ARS": Decimal("1629400.000000")}
