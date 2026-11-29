"""M7a de docs/PLAN_MULTIMONEDA.md: convertir entre mis cuentas (contrato §7.11, DM5 y DM6).

Tasas de la semilla (v_tasa_vigente): ARS 1400, COP 4000, PEN 3.7. Margen único de 1,5 % (DM4), sin comisión fija.
"""
import json
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from apps.cuentas.management.commands.cargar_semilla import Command
from apps.envios.dominio.cotizacion import convertir

D = Decimal
EMAIL = "valeria@demo.mandale.test"
CLAVE = "Clave-de-prueba-123"
ORIGEN = {"HTTP_X_REQUESTED_WITH": "mandale-pwa"}
TASAS = {"USD": D("1"), "ARS": D("1400"), "COP": D("4000")}


def conv(monto, desde, hacia):
    return convertir(monto=D(monto), desde=desde, hacia=hacia, tasa_desde=TASAS[desde], tasa_hacia=TASAS[hacia])


class ConvertirDominioTest(SimpleTestCase):
    """Los 4 casos de referencia de M7 (cálculo puro, el mismo de M2)."""

    def caso(self, c):
        return (c.monto_origen, c.monto_destino, c.tasa_aplicada_ref, c.monto_usd, c.cambio_usd)

    def test_cop_a_ars(self):
        self.assertEqual(self.caso(conv("5000", "COP", "ARS")),
                         (D("5000"), D("1723.75"), D("0.344750"), D("1.250000"), D("0.02")))

    def test_ars_a_usd(self):
        self.assertEqual(self.caso(conv("140000", "ARS", "USD")),
                         (D("140000.00"), D("98.50"), D("0.000704"), D("100.000000"), D("1.50")))

    def test_usd_a_ars(self):
        self.assertEqual(self.caso(conv("100", "USD", "ARS")),
                         (D("100.00"), D("137900.00"), D("1379.000000"), D("100.000000"), D("1.50")))

    def test_minimo_es_1_usd_en_la_moneda_de_origen(self):
        c = conv("3000", "COP", "ARS")
        self.assertEqual((c.monto_usd, c.minimo_origen), (D("0.750000"), D("4000")))
        self.assertFalse(c.alcanza_minimo)
        self.assertTrue(conv("4000", "COP", "ARS").alcanza_minimo)


@override_settings(INTEGRACIONES_OFFLINE=True, GEMINI_API_KEY=None, TELEGRAM_TOKEN=None,
                   SERVICE_KEY="clave-servicio", DEMO_PASSWORD=CLAVE)
class ConversionesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        Command()._accesos(Path(settings.SEMILLA_PATH) / "usuario.csv")

    def setUp(self):
        cache.clear()
        self.app = APIClient()
        login = self.app.post("/api/auth/token", {"email": EMAIL, "password": CLAVE}, format="json", **ORIGEN)
        self.assertEqual(login.status_code, 200, login.content)
        self.app.credentials(HTTP_AUTHORIZATION="Bearer " + login.json()["access"])

    def leer(self, r, status=200):
        self.assertEqual(r.status_code, status, r.content)
        return json.loads(r.content, parse_float=Decimal)

    def post(self, url, datos, status=200):
        return self.leer(self.app.post("/api/" + url, datos, format="json"), status)

    def saldos(self):
        return {c["moneda"]: c["saldo"] for c in self.leer(self.app.get("/api/me/saldo"))["cuentas"]}

    def dar_pesos_colombianos(self, monto="20000"):
        from apps.cuentas.models import Usuario
        from apps.operaciones.servicios import recargar

        recargar(Usuario.objects.get(email=EMAIL), D(monto), "COP", D(monto) / 4000, "Recarga de prueba")

    def operaciones(self):
        from apps.operaciones.models import Operacion

        return Operacion.objects.filter(usuario__email=EMAIL, tipo="conversion").count()

    # --- Casos de referencia por la API ---
    def test_cotizar_cop_a_ars_no_guarda_nada(self):
        self.dar_pesos_colombianos()
        antes = self.operaciones()
        c = self.post("conversiones/cotizar", {"desde": "COP", "hacia": "ARS", "monto": 5000})
        self.assertEqual((c["desde"], c["hacia"], c["monto_origen"], c["monto_destino"], c["tasa_aplicada"],
                          c["monto_usd"], c["cambio_usd"], c["saldo_origen"], c["minimo_origen"]),
                         ("COP", "ARS", D("5000"), D("1723.75"), D("0.34475"), D("1.25"), D("0.02"), D("20000"), D("4000")))
        self.assertEqual(self.operaciones(), antes)

    def test_ars_a_usd(self):
        r = self.post("conversiones", {"desde": "ARS", "hacia": "USD", "monto": 140000, "clave_idempotencia": "a-usd"}, 201)
        self.assertEqual((r["monto_origen"], r["monto_destino"], r["monto_usd"], r["cambio_usd"]),
                         (D("140000"), D("98.5"), D("100"), D("1.5")))
        self.assertEqual(self.saldos(), {"USD": D("2040"), "ARS": D("1489400")})
        from apps.operaciones.models import Asiento, Operacion
        op = Operacion.objects.get(pk=r["operacion_id"])
        self.assertEqual((op.tipo, op.estado, op.categoria_id, op.comision_usd), ("conversion", "completada", "conversiones", 0))
        asientos = sorted((a.cuenta.moneda_id, a.monto) for a in Asiento.objects.filter(operacion=op).select_related("cuenta"))
        self.assertEqual(asientos, [("ARS", D("-140000")), ("USD", D("98.5"))])

    def test_usd_a_ars(self):
        r = self.post("conversiones", {"desde": "USD", "hacia": "ARS", "monto": 100, "clave_idempotencia": "a-ars"}, 201)
        self.assertEqual(r["monto_destino"], D("137900"))
        self.assertEqual(self.saldos(), {"USD": D("1841.5"), "ARS": D("1767300")})

    def test_menos_del_minimo_responde_400_con_el_minimo(self):
        self.dar_pesos_colombianos()
        for url, extra in (("conversiones/cotizar", {}), ("conversiones", {"clave_idempotencia": "poco"})):
            r = self.post(url, {"desde": "COP", "hacia": "ARS", "monto": 3000, **extra}, 400)
            self.assertEqual((r["error"], r["detalles"]["minimo_origen"], r["detalles"]["moneda"]),
                             ("datos_invalidos", D("4000"), "COP"))

    # --- Reglas ---
    def test_saldo_insuficiente(self):
        r = self.post("conversiones", {"desde": "ARS", "hacia": "USD", "monto": 2000000, "clave_idempotencia": "sin"}, 409)
        self.assertEqual((r["error"], r["detalles"]["faltan"], r["detalles"]["moneda"], r["detalles"]["faltan_usd"]),
                         ("saldo_insuficiente", D("370600"), "ARS", D("264.72")))
        self.assertEqual(self.saldos(), {"USD": D("1941.5"), "ARS": D("1629400")})

    def test_misma_moneda_responde_400(self):
        r = self.post("conversiones/cotizar", {"desde": "ARS", "hacia": "ARS", "monto": 5000}, 400)
        self.assertEqual(r["error"], "datos_invalidos")

    def test_moneda_sin_cuenta_de_origen_responde_400_sin_crear_filas(self):
        from apps.cuentas.models import Cuenta

        antes = (Cuenta.objects.count(), self.operaciones())
        for url, extra in (("conversiones/cotizar", {}), ("conversiones", {"clave_idempotencia": "sin-cuenta"})):
            r = self.post(url, {"desde": "BOB", "hacia": "USD", "monto": 100, **extra}, 400)
            self.assertEqual(r["error"], "datos_invalidos")
        self.post("conversiones/cotizar", {"desde": "XYZ", "hacia": "USD", "monto": 100}, 400)
        self.assertEqual((Cuenta.objects.count(), self.operaciones()), antes)

    def test_la_cuenta_de_destino_se_crea_si_no_existe(self):
        r = self.post("conversiones", {"desde": "ARS", "hacia": "PEN", "monto": 14000, "clave_idempotencia": "pen"}, 201)
        self.assertEqual(r["monto_destino"], D("36.45"))
        self.assertEqual(self.saldos()["PEN"], D("36.45"))

    def test_idempotencia(self):
        datos = {"desde": "ARS", "hacia": "USD", "monto": 140000, "clave_idempotencia": "una-vez"}
        primera = self.post("conversiones", datos, 201)
        segunda = self.post("conversiones", datos, 201)
        self.assertEqual(primera["operacion_id"], segunda["operacion_id"])
        self.assertEqual(self.saldos()["ARS"], D("1489400"))  # se debitó una sola vez
        r = self.post("conversiones", {**datos, "monto": 150000}, 409)
        self.assertEqual(r["error"], "clave_repetida_otros_datos")

    def test_rendimiento_incluye_la_conversion(self):
        self.post("conversiones", {"desde": "ARS", "hacia": "USD", "monto": 140000, "clave_idempotencia": "rend"}, 201)
        r = self.leer(self.app.get("/api/me/rendimiento"))
        self.assertEqual((r["guardado_usd"], r["pesos_usados"]), (D("598.5"), D("714000")))

    def test_recarga_de_un_envio_lleva_el_margen(self):
        """DM5: 59 USD de recarga cuestan 59 × 1400 / 0,985 = 83857,87 ARS (antes 82600)."""
        mama = next(d["id"] for d in self.leer(self.app.get("/api/destinatarios"))["destinatarios"] if d["nombre"] == "Mamá")
        c = self.post("envios/cotizar", {"destinatario_id": mama, "monto": 2000})
        self.assertEqual((c["recarga"]["usd"], c["recarga"]["monto_local"]), (D("59"), D("83857.87")))
        datos = {"destinatario_id": mama, "monto_usd": 2000, "recargar": True, "senales": {"cambios_pestana": 3},
                 "clave_idempotencia": "con-recarga-margen"}
        op = self.post("envios/evaluar", datos, 201)
        url = "envios/" + op["operacion_id"] + "/"
        self.post(url + "proposito", {"proposito": "familia"})
        r = self.post(url + "confirmar", {"clave_idempotencia": "con-recarga-margen"})
        self.assertEqual((r["recarga"]["usd"], r["recarga"]["monto_local"]), (D("59"), D("83857.87")))
        self.assertEqual(self.saldos(), {"USD": D("0"), "ARS": D("1545542.13")})
        # tasa_aplicada con la convención del contrato: USD por 1 ARS = 1/1400 × 0,985 (no 1400 ni 1421,32)
        from apps.operaciones.models import Operacion
        recarga = Operacion.objects.get(pk=r["recarga"]["operacion_id"])
        self.assertEqual((recarga.tipo, recarga.moneda_origen_id, recarga.moneda_destino_id, recarga.tasa_aplicada),
                         ("conversion", "ARS", "USD", D("0.000704")))

    def test_el_bot_no_puede_convertir(self):
        bot = APIClient()
        bot.credentials(HTTP_X_SERVICE_KEY="clave-servicio")
        r = bot.post("/api/conversiones/cotizar", {"desde": "ARS", "hacia": "USD", "monto": 140000}, format="json")
        self.assertEqual(r.status_code, 403)
