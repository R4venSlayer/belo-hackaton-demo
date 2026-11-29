"""Cifras de la semilla de Valeria (docs/contratos_api.md §12, filas de gestión del dinero) y pruebas
que demuestran los problemas A1 y A2 de backend/PLAN.md (paso 1.1 de la sección 6).

Los montos se comparan con Decimal: la respuesta se lee con json.loads(parse_float=Decimal), así que
1941.5 llega como Decimal("1941.5") y no pasa por float.

Las pruebas de A1 y A2 FALLAN hasta que se corrijan esos ajustes (pasos 1.2 y 1.3 del plan).

Correr: DATABASE_URL="$DATABASE_ADMIN_URL" python manage.py test apps.gestion
"""
import json
import time
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.cuentas.management.commands.cargar_semilla import Command
from apps.proveedor.integraciones.http import ServicioNoDisponible
from apps.referencia.models import TasaCambio

EMAIL = "valeria@demo.mandale.test"
CLAVE = "Clave-de-prueba-123"
ORIGEN = {"HTTP_X_REQUESTED_WITH": "mandale-pwa"}
D = Decimal

# Reloj de diciembre: después del último punto de la serie simulada (30-11-2026, ARS 1400).
DICIEMBRE = datetime(2026, 12, 5, 15, 0, tzinfo=UTC)

# Mercado simulado (nunca se llama a internet): USDT en Argentina a ~1.745 ARS (CriptoYa) y
# referencias de ExchangeRate-API. Bolivia no tiene precio en CriptoYa: cae a la referencia (6.96).
AHORA = time.time()
CRIPTOYA_ARS = {
    "a": {"ask": 1750, "totalAsk": 1760, "bid": 1730, "totalBid": 1720, "time": AHORA},
    "b": {"ask": 1745, "totalAsk": 1755, "bid": 1735, "totalBid": 1728, "time": AHORA},
    "c": {"ask": 1748, "totalAsk": 1758, "bid": 1738, "totalBid": 1725, "time": AHORA},
}
ERAPI = {"result": "success", "time_last_update_unix": int(AHORA),
         "rates": {"ARS": 1600.5, "BRL": 5.58, "BOB": 6.96, "COP": 3570, "PEN": 3.46, "CLP": 1040}}


def mercado_simulado(url, params=None):
    if "criptoya.com/api/usdt/ars" in url:
        return CRIPTOYA_ARS
    if "open.er-api.com" in url:
        return ERAPI
    raise ServicioNoDisponible(f"sin red en pruebas: {url}")


def leer(respuesta):
    """JSON de la respuesta con los números decimales como Decimal (sin pasar por float)."""
    return json.loads(respuesta.content, parse_float=Decimal)


@override_settings(INTEGRACIONES_OFFLINE=True, GEMINI_API_KEY=None, TELEGRAM_TOKEN=None, DEMO_PASSWORD=CLAVE)
class CifrasValeriaTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        Command()._accesos(Path(settings.SEMILLA_PATH) / "usuario.csv")

    def setUp(self):
        cache.clear()
        self.app = self.cliente()

    def cliente(self) -> APIClient:
        c = APIClient()
        r = c.post("/api/auth/token", {"email": EMAIL, "password": CLAVE}, format="json", **ORIGEN)
        self.assertEqual(r.status_code, 200, r.content)
        c.credentials(HTTP_AUTHORIZATION="Bearer " + r.json()["access"])
        return c

    def get(self, ruta, cliente=None):
        r = (cliente or self.app).get("/api/me/" + ruta)
        self.assertEqual(r.status_code, 200, r.content)
        return leer(r)

    # --- §12: una prueba por fila de gestión del dinero -----------------------------------

    def test_saldo(self):
        """USD 1941.5 · ARS 1629400 · total ≈ 3105.36"""
        r = self.get("saldo")
        saldos = {c["moneda"]: c["saldo"] for c in r["cuentas"]}
        self.assertEqual(saldos, {"USD": D("1941.5"), "ARS": D("1629400")})
        self.assertEqual(r["tasa_usada"], {"ARS": D("1400")})
        self.assertEqual(r["total_usd"], D("3105.36"))

    def test_resumen_noviembre(self):
        """2400 (2) recibido · 400 (2) enviado · 610 (9) gastado · 1.0 comisiones"""
        r = self.get("resumen?mes=2026-11")
        self.assertEqual(
            (r["mes"], r["recibido"], r["n_recibidos"], r["enviado"], r["n_envios"], r["gastado"], r["n_gastos"],
             r["comisiones"]),
            ("2026-11", D("2400"), 2, D("400"), 2, D("610"), 9, D("1.0")))

    def test_por_destinatario_mama(self):
        """2200 en 11 envíos · 5.5 comisiones"""
        r = self.get("por-destinatario?anio=2026&destinatario=Mamá")
        self.assertEqual((r["destinatario"], r["anio"], r["total_usd"], r["n_envios"], r["comisiones_usd"]),
                         ("Mamá", 2026, D("2200"), 11, D("5.5")))

    def test_gasto_por_categoria_noviembre(self):
        """total 1010 (envíos 400, arriendo 320, servicios 140, compras 96, suscripciones 54)"""
        r = self.get("gasto-por-categoria?mes=2026-11")
        self.assertEqual(r["total"], D("1010"))
        self.assertEqual([(c["categoria"], c["total"]) for c in r["categorias"]],
                         [("envios", D("400")), ("arriendo", D("320")), ("servicios", D("140")),
                          ("compras", D("96")), ("suscripciones", D("54"))])

    def test_rendimiento(self):
        """500 USD por 574000 ARS · valor hoy 700000 · +21.95%"""
        r = self.get("rendimiento")
        self.assertEqual((r["guardado_usd"], r["pesos_usados"], r["valor_hoy_local"], r["tasa_hoy"],
                          r["diferencia_local"], r["diferencia_pct"]),
                         (D("500"), D("574000"), D("700000"), D("1400"), D("126000"), D("21.95")))

    def test_alertas(self):
        """1 cobro duplicado: Música streaming, 11.99 × 2"""
        alertas = self.get("alertas")["alertas"]
        self.assertEqual(len(alertas), 1)
        a = alertas[0]
        self.assertEqual((a["tipo"], a["mes"], a["comercio"], a["monto"], a["veces"], len(a["operaciones"])),
                         ("cobro_duplicado", "2026-11", "Música streaming", D("11.99"), 2, 2))

    # --- A1: tasas en vivo dentro de tasa_cambio -------------------------------------------

    @override_settings(TASAS_EN_VIVO=True)  # el caso de riesgo: la cotización usa el mercado en vivo
    @patch("apps.proveedor.integraciones.mercado.obtener_json", side_effect=mercado_simulado)
    def test_a1_cotizar_no_registra_la_tasa_en_vivo_en_tasa_cambio(self, _red):
        """Cotizar a Mamá (BOB) con el mercado en vivo no debe escribir en mandale.tasa_cambio."""
        mama = next(d["id"] for d in self.app.get("/api/destinatarios").json()["destinatarios"] if d["nombre"] == "Mamá")
        antes = TasaCambio.objects.count()
        r = self.app.post("/api/envios/cotizar", {"destinatario_id": mama, "monto": 200}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["fuente_tasa"]["en_vivo"])
        self.assertEqual(self.get("saldo")["total_usd"], D("3105.36"))
        self.assertEqual(self.get("rendimiento")["diferencia_pct"], D("21.95"))
        self.assertEqual(TasaCambio.objects.count(), antes, "cotizar guardó la tasa en vivo en tasa_cambio")

    @override_settings(TASAS_EN_VIVO=True)  # el caso de riesgo: la cotización usa el mercado en vivo
    @patch("apps.proveedor.integraciones.mercado.obtener_json", side_effect=mercado_simulado)
    def test_a1_cotizar_en_pesos_no_cambia_saldo_ni_rendimiento(self, _red):
        """Cotizar un envío a Argentina (ARS) en diciembre, con USDT en vivo a ~1.745: el saldo y el
        rendimiento deben seguir en 3105.36 y 21.95 (D1: la tasa de la demo es la de la serie)."""
        nuevo = self.app.post("/api/destinatarios", {"nombre": "Jorge", "pais": "AR", "relacion": "otro",
                                                     "metodo": "cuenta_bancaria",
                                                     "identificador": "2850731800004815162348"}, format="json")
        self.assertEqual(nuevo.status_code, 201, nuevo.content)
        with patch("django.utils.timezone.now", return_value=DICIEMBRE):
            r = self.app.post("/api/envios/cotizar", {"destinatario_id": nuevo.json()["id"], "monto": 200}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["fuente_tasa"]["en_vivo"])
        self.assertEqual(self.get("saldo")["total_usd"], D("3105.36"))
        self.assertEqual(self.get("rendimiento")["diferencia_pct"], D("21.95"))

    # --- A2: mes por defecto ----------------------------------------------------------------

    def test_a2_resumen_sin_mes_en_diciembre_devuelve_noviembre(self):
        """Con el reloj en diciembre de 2026, GET /api/me/resumen sin "mes" debe devolver noviembre,
        el último mes con movimientos (2400 / 400 / 610 / 1.0)."""
        with patch("django.utils.timezone.now", return_value=DICIEMBRE):
            r = self.get("resumen", cliente=self.cliente())
        self.assertEqual((r["mes"], r["recibido"], r["enviado"], r["gastado"], r["comisiones"]),
                         ("2026-11", D("2400"), D("400"), D("610"), D("1.0")))
