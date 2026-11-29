"""Crédito por HTTP con la semilla (docs/contratos_api.md §13 y §15). El reloj queda fijo en la fecha de la semilla."""
from datetime import datetime, timedelta, timezone as tz
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.db.models import Sum
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.credito.models import Credito, Cuota, ParametroPaisCredito, PerfilFinanciero
from apps.cuentas.management.commands.cargar_semilla import Command
from apps.cuentas.models import Cuenta, Usuario
from apps.operaciones.models import Asiento, Operacion

HOY = datetime(2026, 11, 28, 15, tzinfo=tz.utc)


@override_settings(INTEGRACIONES_OFFLINE=True, GEMINI_API_KEY=None, TELEGRAM_TOKEN=None,
                   SERVICE_KEY="clave-servicio", DEMO_PASSWORD="Clave-de-prueba-123")
class CreditoTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        Command()._accesos(Path(settings.SEMILLA_PATH) / "usuario.csv")

    def setUp(self):
        cache.clear()
        reloj = patch("django.utils.timezone.now", return_value=HOY)
        self.reloj = reloj.start()
        self.addCleanup(reloj.stop)

    # ---------- ayudas ----------
    def como(self, nombre: str) -> APIClient:
        self.usuario = Usuario.objects.get(email=f"{nombre}@demo.mandale.test")
        cliente = APIClient()
        cliente.force_authenticate(self.usuario.auth_user)
        self.cliente = cliente
        return cliente

    def pedir(self, metodo: str, ruta: str, datos=None, status=200):
        r = getattr(self.cliente, metodo)("/api/" + ruta, datos or {}, format="json")
        self.assertEqual(r.status_code, status, r.content)
        return r.json()

    def saldo(self, moneda: str, tipo: str = "principal") -> D:
        c = Cuenta.objects.filter(usuario=self.usuario, moneda_id=moneda, tipo=tipo).first()
        return c.saldo if c else D(0)

    def otorgar(self, monto, plazo, clave="c1"):
        oferta = self.pedir("post", "credito/ofertas", {"monto": monto, "plazo_meses": plazo,
                                                        "clave_idempotencia": f"oferta-{clave}"}, 201)
        r = self.pedir("post", f"credito/ofertas/{oferta['id']}/aceptar",
                       {"acepta_terminos": True, "clave_idempotencia": f"acepto-{clave}"}, 201)
        return oferta, r

    def assertLibroCuadra(self):
        for c in Cuenta.objects.filter(usuario=self.usuario):
            total = Asiento.objects.filter(cuenta=c).aggregate(s=Sum("monto"))["s"] or D(0)
            self.assertEqual(c.saldo, total, c.moneda_id)
        for cr in Credito.objects.filter(usuario=self.usuario, estado__in=("vigente", "en_mora")):
            pendiente = Cuota.objects.filter(credito=cr).exclude(estado="pagada").aggregate(s=Sum("capital"))["s"]
            self.assertEqual(cr.saldo_capital, pendiente or D(0))

    # ---------- §15: lo esperado de cada persona ----------
    def test_perfiles_de_las_personas(self):
        esperado = {"valeria": ("B", "USD", "personal", 2000), "jorge": ("C", "ARS", "personal", 250000),
                    "rosa": ("D", "USD", "constructor", 216), "martin": ("C", "COP", None, 0)}
        for nombre, (categoria, moneda, producto, limite) in esperado.items():
            self.como(nombre)
            p = self.pedir("get", "credito/perfil")
            self.assertEqual((p["categoria"], p["moneda"], p["producto"], p["limite"]),
                             (categoria, moneda, producto, limite), nombre)
            self.assertEqual(sum(f["puntos"] for f in p["factores"]), p["puntaje"])
            self.assertTrue(all(f["explicacion"] for f in p["factores"]))
            self.assertFalse({f["factor"] for f in p["factores"]} & {"segmento", "nacionalidad", "pais_origen"})
        self.assertEqual(p["motivo"]["codigo"], "mora_vigente")
        self.assertIn("Paga la cuota vencida para volver a pedir un crédito.", p["como_mejorar"])

    def test_simular_no_guarda_y_valida(self):
        self.como("valeria")
        antes = (Operacion.objects.count(), Credito.objects.count())
        s = self.pedir("post", "credito/simular", {"monto": 2000, "plazo_meses": 12})
        self.assertEqual((s["moneda"], s["tna"], len(s["cronograma"])), ("USD", 0.32, 12))
        self.assertGreater(s["cft"], s["tea"])
        self.assertEqual(s["monto_neto"], 1960)  # 2 % de otorgamiento, sin impuestos en AR
        self.assertEqual(round(sum(f["total"] for f in s["cronograma"]), 2), s["total_a_pagar"])
        self.assertEqual(self.pedir("post", "credito/simular", {"monto": 2500, "plazo_meses": 12}, 409)["error"],
                         "supera_limite")
        self.assertEqual(self.pedir("post", "credito/simular", {"monto": 500, "plazo_meses": 24}, 400)["error"],
                         "datos_invalidos")
        self.assertEqual(antes, (Operacion.objects.count(), Credito.objects.count()))

    def test_tope_de_tasa_del_pais(self):
        ParametroPaisCredito.objects.filter(pais_id="AR").update(tope_tea=D("0.30"))
        self.como("valeria")
        r = self.pedir("post", "credito/simular", {"monto": 1000, "plazo_meses": 6}, 409)
        self.assertEqual(r["error"], "tope_tasa_pais")

    def test_sin_capacidad_de_pago(self):
        self.como("jorge")
        # 250.000 ARS a 3 meses: la cuota (~95.000) entra en 30 % de 550.000; con obligaciones declaradas, no
        PerfilFinanciero.objects.filter(usuario=self.usuario).update(
            obligaciones_mensuales=D("100000"))
        r = self.pedir("post", "credito/simular", {"monto": 250000, "plazo_meses": 3}, 409)
        self.assertEqual(r["error"], "sin_capacidad_pago")

    # ---------- oferta, aceptación y pagos ----------
    def test_oferta_aceptar_pagar_y_cancelar(self):
        self.como("valeria")
        usd = self.saldo("USD")
        datos = {"monto": 1000, "plazo_meses": 6, "clave_idempotencia": "oferta-1"}
        oferta = self.pedir("post", "credito/ofertas", datos, 201)
        self.assertEqual(self.pedir("post", "credito/ofertas", datos, 201)["id"], oferta["id"])
        self.assertEqual(self.pedir("post", "credito/ofertas", {**datos, "monto": 900}, 409)["error"],
                         "clave_repetida_otros_datos")
        self.assertEqual(oferta["vence_en"], "2026-11-30T15:00:00Z")

        url = f"credito/ofertas/{oferta['id']}/aceptar"
        self.assertEqual(self.pedir("post", url, {"acepta_terminos": False, "clave_idempotencia": "a1"}, 400)["error"],
                         "debe_aceptar_terminos")
        aceptado = self.pedir("post", url, {"acepta_terminos": True, "clave_idempotencia": "a1"}, 201)
        self.assertEqual(self.pedir("post", url, {"acepta_terminos": True, "clave_idempotencia": "a1"}, 201), aceptado)
        self.assertEqual(self.pedir("post", url, {"acepta_terminos": True, "clave_idempotencia": "a2"}, 409)["error"],
                         "estado_invalido")
        self.assertEqual(self.saldo("USD"), usd + D("980"))
        self.assertEqual(aceptado["saldos"]["USD"], float(usd + 980))

        cid = aceptado["credito_id"]
        detalle = self.pedir("get", f"creditos/{cid}")
        self.assertEqual((detalle["estado"], len(detalle["cuotas"]), detalle["proxima_cuota"]["numero"]),
                         ("vigente", 6, 1))
        self.assertEqual(detalle["cuotas"][0]["vencimiento"], "2026-12-28")
        # Cancelar el mismo día: solo el capital, sin intereses
        self.assertEqual(detalle["total_para_cancelar"], 1000)

        pago = self.pedir("post", f"creditos/{cid}/pagar", {"tipo": "cuota", "clave_idempotencia": "p1"})
        imp = pago["imputacion"]
        self.assertEqual(list(imp)[:5], ["punitorio", "interes", "iva", "seguro", "capital"])
        self.assertEqual(imp["interes"], round(1000 * 0.32 / 12, 2))
        self.assertEqual(imp["iva"], round(imp["interes"] * 0.21, 2))
        self.assertEqual(imp["cuotas"], [1])
        self.assertEqual(self.pedir("post", f"creditos/{cid}/pagar", {"tipo": "cuota", "clave_idempotencia": "p1"}),
                         pago)
        self.assertEqual(self.pedir("post", f"creditos/{cid}/pagar", {"tipo": "total", "clave_idempotencia": "p1"},
                                    409)["error"], "clave_repetida_otros_datos")

        # Un mes después: cancelación total con el interés de los días corridos de la cuota 2
        self.reloj.return_value = HOY + timedelta(days=45)
        total = self.pedir("get", f"creditos/{cid}")["total_para_cancelar"]
        fin = self.pedir("post", f"creditos/{cid}/pagar", {"tipo": "total", "clave_idempotencia": "p2"})
        self.assertEqual((fin["estado"], fin["saldo_capital"], fin["monto"]), ("cancelado", 0, total))
        self.assertEqual(self.pedir("post", f"creditos/{cid}/pagar", {"tipo": "cuota", "clave_idempotencia": "p3"},
                                    409)["error"], "estado_invalido")
        self.assertLibroCuadra()
        movimientos = Operacion.objects.filter(usuario=self.usuario, categoria_id="credito")
        self.assertEqual(sorted(movimientos.values_list("tipo", flat=True)),
                         ["desembolso", "pago_credito", "pago_credito"])

    def test_adelanto_recalcula_las_cuotas(self):
        self.como("valeria")
        _, aceptado = self.otorgar(1200, 12)
        cid = aceptado["credito_id"]
        cuota_antes = self.pedir("get", f"creditos/{cid}")["cuota"]
        r = self.pedir("post", f"creditos/{cid}/pagar", {"tipo": "adelanto", "monto": 300, "clave_idempotencia": "ad"})
        self.assertEqual((r["imputacion"]["capital"], r["saldo_capital"]), (300, 900))
        detalle = self.pedir("get", f"creditos/{cid}")
        self.assertLess(detalle["cuota"], cuota_antes)
        self.assertEqual(len([c for c in detalle["cuotas"] if c["estado"] == "pendiente"]), 12)
        self.assertLibroCuadra()
        self.assertEqual(self.pedir("post", f"creditos/{cid}/pagar",
                                    {"tipo": "adelanto", "monto": 5000, "clave_idempotencia": "ad2"}, 400)["error"],
                         "datos_invalidos")

    def test_arrepentimiento(self):
        self.como("valeria")
        usd = self.saldo("USD")
        _, aceptado = self.otorgar(1000, 6)
        cid = aceptado["credito_id"]
        r = self.pedir("post", f"creditos/{cid}/arrepentimiento", {"clave_idempotencia": "arr"})
        self.assertEqual((r["estado"], r["monto"]), ("arrepentido", 980))  # devuelve lo recibido, sin intereses
        self.assertEqual(self.saldo("USD"), usd)
        self.assertLibroCuadra()
        # Otro crédito, fuera de los 10 días de AR
        _, otro = self.otorgar(500, 6, clave="c2")
        self.reloj.return_value = HOY + timedelta(days=11)
        r = self.pedir("post", f"creditos/{otro['credito_id']}/arrepentimiento", {"clave_idempotencia": "arr2"}, 409)
        self.assertEqual(r["error"], "fuera_de_plazo")

    def test_oferta_vencida(self):
        self.como("jorge")
        oferta = self.pedir("post", "credito/ofertas", {"monto": 200000, "plazo_meses": 6,
                                                        "clave_idempotencia": "o"}, 201)
        self.assertEqual(oferta["moneda"], "ARS")
        self.reloj.return_value = HOY + timedelta(hours=49)
        r = self.pedir("post", f"credito/ofertas/{oferta['id']}/aceptar",
                       {"acepta_terminos": True, "clave_idempotencia": "a"}, 409)
        self.assertEqual(r["error"], "oferta_vencida")

    def test_jorge_recibe_en_pesos(self):
        self.como("jorge")
        ars = self.saldo("ARS")
        oferta, r = self.otorgar(250000, 9)
        self.assertEqual((oferta["moneda"], oferta["otorgamiento"]), ("ARS", 7500))  # 3 % en la categoría C
        self.assertEqual(self.saldo("ARS"), ars + D("242500"))
        # La cuota del crédito nuevo cuenta como obligación en la próxima evaluación
        p = self.pedir("get", "credito/perfil")
        self.assertLess(p["cuota_maxima"], 165000)

    def test_rosa_credito_constructor_con_garantia(self):
        self.como("rosa")
        usd = self.saldo("USD")
        oferta, r = self.otorgar(216, 6)
        self.assertEqual((oferta["producto"], oferta["moneda"], oferta["tna"]), ("constructor", "USD", 0.12))
        self.assertEqual(r["monto_garantia"], 240)  # 216 / 0,9
        self.assertEqual(self.saldo("USD", "ahorro"), D("240"))
        self.assertEqual(oferta["impuestos"], 0.65)  # ITF de Bolivia, 0,30 %
        self.assertEqual(self.saldo("USD"), usd - 240 + D("215.35"))
        fin = self.pedir("post", f"creditos/{r['credito_id']}/pagar", {"tipo": "total", "clave_idempotencia": "t"})
        self.assertEqual(fin["estado"], "cancelado")
        self.assertEqual(fin["imputacion"]["garantia_liberada"], 240)
        self.assertEqual(self.saldo("USD", "ahorro"), 0)
        self.assertEqual(self.saldo("USD"), usd - D("0.65"))  # cancelado el mismo día: sin intereses, solo el ITF
        self.assertLibroCuadra()

    def test_martin_en_mora_paga_la_cuota_vencida(self):
        self.como("martin")
        self.assertEqual(self.pedir("post", "credito/simular", {"monto": 300000, "plazo_meses": 6}, 409)["error"],
                         "mora_vigente")
        credito = self.pedir("get", "creditos")["creditos"][0]
        self.assertEqual((credito["estado"], credito["saldo_capital"], credito["dias_atraso"], credito["tramo_mora"]),
                         ("en_mora", 475091.55, 10, "1-30"))
        vencida = credito["proxima_cuota"]
        self.assertEqual((vencida["numero"], vencida["estado"]), (3, "vencida"))
        # Punitorio: capital × 22 % × 0,05 / 365 × 10 días
        self.assertEqual(vencida["punitorio"], round(vencida["capital"] * 0.22 * 0.05 / 365 * 10, 2))
        self.assertEqual(credito["punitorio_a_hoy"], vencida["punitorio"])

        pago = self.pedir("post", f"creditos/{credito['id']}/pagar", {"tipo": "cuota", "clave_idempotencia": "m3"})
        self.assertEqual((pago["estado"], pago["imputacion"]["cuotas"]), ("vigente", [3]))
        self.assertEqual(pago["imputacion"]["punitorio"], vencida["punitorio"])
        self.assertEqual(pago["monto"], vencida["total"])
        self.assertEqual(self.pedir("get", "credito/perfil")["motivo"], None)
        self.assertLibroCuadra()

    def test_debito_automatico_y_propiedad(self):
        self.como("martin")
        cid = self.pedir("get", "creditos")["creditos"][0]["id"]
        self.assertTrue(self.pedir("patch", f"creditos/{cid}", {"debito_automatico": True})["debito_automatico"])
        self.como("valeria")
        self.pedir("get", f"creditos/{cid}", status=404)
        self.pedir("post", f"creditos/{cid}/pagar", {"tipo": "cuota", "clave_idempotencia": "x"}, 404)

    # ---------- permisos: el bot solo consulta ----------
    def test_bot_no_opera(self):
        bot = APIClient()
        bot.credentials(HTTP_X_SERVICE_KEY="clave-servicio")
        self.assertEqual(bot.get("/api/credito/perfil").json()["error"], "no_vinculado")
        for ruta in ("credito/simular", "credito/ofertas"):
            self.assertEqual(bot.post("/api/" + ruta, {"monto": 1, "plazo_meses": 3}, format="json").status_code, 403)
        self.assertEqual(APIClient().get("/api/creditos").status_code, 401)
