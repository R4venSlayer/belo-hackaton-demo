"""Pruebas de punta a punta de la API: sesión, evaluación, ejecución y libro contable."""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.cuentas.models import Usuario
from apps.envios.models import Envio
from apps.gestion.models import Movimiento

SEMILLA = str((__import__("pathlib").Path(__file__).resolve().parents[4] / "ml" / "data" / "semilla"))

ROSA = {"monto": "200000", "moneda": "COP", "pais": "CO", "clave": "3104567890", "nombre": "mi mamá"}
ESTAFA = {
    "monto": "400", "moneda": "USD", "pais": "AR", "clave": "2850731800004815162348", "nombre": "mi hijo",
    "texto_pedido": "Pasale 400 dólares a mi hijo",
    "mensaje_contexto": "Hola ma, soy Mateo, cambié de número. Necesito que me transfieras urgente. No le digas a papá",
}


@override_settings(SEMILLA_PATH=SEMILLA, INTEGRACIONES_OFFLINE=True)  # sin red: tasas de respaldo
@patch("apps.envios.servicios.hora_brasil", return_value=14)
class ApiTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        with patch.dict("os.environ", {"DEMO_PASSWORD": "Clave-de-prueba-123"}):
            call_command("cargar_semilla", verbosity=0)

    def setUp(self):
        cache.clear()  # los límites de uso viven en la caché
        self.c = APIClient(enforce_csrf_checks=True)
        self.ingresar("valentina@demo.mandale.app", "Clave-de-prueba-123")

    # ---------- helpers ----------
    def csrf(self):
        self.c.get("/api/auth/csrf")
        return {"HTTP_X_CSRFTOKEN": self.c.cookies["csrftoken"].value}

    def post(self, url, data=None):
        return self.c.post(url, data or {}, format="json", **self.csrf())

    def ingresar(self, email, password):
        self.c.logout()
        r = self.post("/api/auth/ingresar", {"email": email, "password": password})
        self.assertEqual(r.status_code, 200, r.content)
        return r

    def saldo(self, alias="valen"):
        return Usuario.objects.get(alias=alias).cuenta("USD").saldo

    def evaluar(self, datos):
        r = self.post("/api/envios/evaluar", datos)
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    # ---------- sesión ----------
    def test_registro_y_csrf(self, _h):
        anon = APIClient(enforce_csrf_checks=True)
        r = anon.post("/api/auth/registro", {"nombre": "Ana", "email": "ana@x.com", "password": "Otra-clave-9876"}, format="json")
        self.assertEqual(r.status_code, 403)  # sin token CSRF
        anon.get("/api/auth/csrf")
        r = anon.post("/api/auth/registro", {"nombre": "Ana", "email": "ana@x.com", "password": "Otra-clave-9876", "alias": "$ana_x"},
                      format="json", HTTP_X_CSRFTOKEN=anon.cookies["csrftoken"].value)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["alias"], "ana_x")
        self.assertEqual(anon.get("/api/me").json()["saldo_usd"], "0.00")

    def test_requiere_sesion(self, _h):
        self.assertEqual(APIClient().get("/api/me").status_code, 403)

    def test_credenciales_incorrectas(self, _h):
        self.c.logout()
        r = self.post("/api/auth/ingresar", {"email": "valentina@demo.mandale.app", "password": "mala"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["error"], "authentication_failed")

    # ---------- envíos ----------
    def test_envio_habitual_completo(self, _h):
        antes = self.saldo()
        e = self.evaluar(ROSA)
        ev = e["evaluacion"]
        self.assertEqual(ev["recomendada"], "local")
        self.assertEqual(ev["riesgo"]["nivel"], "bajo")
        self.assertTrue(ev["puede_enviar"])
        r = self.post(f"/api/envios/{e['id']}/ejecutar")
        self.assertEqual(r.status_code, 200, r.content)
        d = r.json()
        self.assertEqual(d["estado"], "completado")
        self.assertGreaterEqual(Decimal(d["recibe_monto"]), Decimal("200000"))
        self.assertEqual(self.saldo(), antes - Decimal(d["envia_usd"]))
        mov = Movimiento.objects.filter(envio_id=e["id"]).get()
        self.assertEqual(mov.saldo_resultante, self.saldo())
        self.assertEqual(self.c.get("/api/destinatarios").json()[0]["titular"], "Rosa Elena Martínez")
        # El mismo envío no se ejecuta dos veces
        self.assertEqual(self.post(f"/api/envios/{e['id']}/ejecutar").status_code, 409)

    def test_typo_bloquea_y_sugiere(self, _h):
        e = self.evaluar({"monto": "300", "moneda": "USD", "pais": "BR", "clave": "74382091613", "nombre": "Ana Souza"})
        ev = e["evaluacion"]
        self.assertFalse(ev["puede_enviar"])
        self.assertEqual(ev["destinatario"]["sugerencia"]["clave"], "74382019613")
        r = self.post(f"/api/envios/{e['id']}/ejecutar")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["error"], "envio_bloqueado")

    def test_riesgo_alto_exige_confirmacion_y_pausa(self, _h):
        e = self.evaluar(ESTAFA)
        self.assertEqual(e["estado"], "en_pausa")
        self.assertEqual(e["evaluacion"]["riesgo"]["nivel"], "alto")
        url = f"/api/envios/{e['id']}/ejecutar"
        r = self.post(url)
        self.assertEqual(r.status_code, 428)
        self.assertIn("pregunta", r.json())
        conf = {"confirmaciones": {"verifico_otro_canal": True, "acepta_riesgo": True}}
        r = self.post(url, conf)
        self.assertEqual(r.status_code, 428)
        self.assertIsInstance(r.json()["espera_segundos"], int)
        Envio.objects.filter(pk=e["id"]).update(pausa_hasta=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.post(url, conf).status_code, 200)

    def test_cancelar_cuenta_como_estafa_frenada(self, _h):
        e = self.evaluar(ESTAFA)
        self.assertEqual(self.post(f"/api/envios/{e['id']}/cancelar").json()["estado"], "cancelado")
        self.assertEqual(self.c.get("/api/me/resumen").json()["estafas_frenadas"], 1)

    def test_ruta_interna_acredita_al_receptor(self, _h):
        antes = self.saldo("carlosp")
        e = self.evaluar({"monto": "150", "moneda": "USD", "pais": "MX", "clave": "012180015593621844", "nombre": "Carlos Pérez"})
        self.assertEqual(e["evaluacion"]["recomendada"], "interno")
        r = self.post(f"/api/envios/{e['id']}/ejecutar", {"ruta": "interno"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.saldo("carlosp"), antes + Decimal("150"))
        self.assertTrue(r.json()["referencia"].startswith("INT-"))

    def test_saldo_insuficiente(self, _h):
        e = self.evaluar({"monto": "5000", "moneda": "USD", "pais": "MX", "clave": "012180015593621844", "nombre": "Carlos Pérez"})
        self.assertIn("SALDO_INSUFICIENTE", [b["codigo"] for b in e["evaluacion"]["bloqueos"]])

    def test_cotizacion_vencida_que_cambio_pide_reconfirmar(self, _h):
        e = self.evaluar(ROSA)
        envio = Envio.objects.get(pk=e["id"])
        ev = envio.evaluacion
        next(r for r in ev["rutas"] if r["id"] == "local")["envia_usd"] = "40.00"  # simula una tasa vieja muy distinta
        Envio.objects.filter(pk=envio.pk).update(evaluacion=ev, vigente_hasta=timezone.now() - timedelta(seconds=1))
        r = self.post(f"/api/envios/{e['id']}/ejecutar")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["error"], "cotizacion_cambio")
        self.assertEqual(self.post(f"/api/envios/{e['id']}/ejecutar").status_code, 200)  # ya con la nueva cotización

    def test_moneda_que_no_corresponde(self, _h):
        r = self.post("/api/envios/evaluar", {"monto": "10", "moneda": "BRL", "pais": "MX", "clave": "012180015593621844"})
        self.assertEqual(r.status_code, 400)

    def test_no_se_ven_envios_ajenos(self, _h):
        e = self.evaluar(ROSA)
        self.ingresar("lucia@demo.mandale.app", "Clave-de-prueba-123")
        self.assertEqual(self.c.get(f"/api/envios/{e['id']}").status_code, 404)
        self.assertEqual(self.post(f"/api/envios/{e['id']}/ejecutar").status_code, 404)

    # ---------- gestión ----------
    def test_deposito_con_limite(self, _h):
        antes = self.saldo()
        self.assertEqual(self.post("/api/me/depositos", {"monto": "1000"}).status_code, 201)
        self.assertEqual(self.post("/api/me/depositos", {"monto": "1000"}).status_code, 201)
        r = self.post("/api/me/depositos", {"monto": "1"})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["disponible_usd"], "0.00")
        self.assertEqual(self.saldo(), antes + Decimal("2000"))
        self.assertEqual(self.c.get("/api/me/movimientos").json()[0]["tipo"], "deposito")

    def test_interpretar_local(self, _h):
        r = self.post("/api/ia/interpretar", {"texto": "Mándale 200 mil pesos a mi mamá en Bogotá al 3104567890"})
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d["fuente"], "local")
        self.assertEqual(d["datos"]["pais"], "CO")

    def test_senal_de_ia_se_guarda_en_el_servidor(self, _h):
        senal = {"nivel": "alto", "patron": "soporte_falso", "explicacion": "Te piden una cuenta segura.", "pregunta": "¿Llamaste al banco?"}
        ia = {"datos": {"monto": 50, "moneda": "USD", "pais": "MX", "nombre": "Carlos Pérez", "clave": "012180015593621844", "proposito": None},
              "senal": senal, "respuesta": "Listo.", "fuente": "openai"}
        with patch("apps.ia.servicio.interpretar", return_value=ia):
            r = self.post("/api/ia/interpretar", {"texto": "x", "mensaje": "y"}).json()
        self.assertNotIn("usuario", r)
        e = self.evaluar({**ROSA, "interpretacion": r["interpretacion"]})
        self.assertIn("IA", [s["codigo"] for s in e["evaluacion"]["riesgo"]["senales"]])
        self.assertEqual(e["evaluacion"]["riesgo"]["pregunta"], "¿Llamaste al banco?")
        # Otro usuario no puede reutilizar la interpretación ajena
        self.ingresar("lucia@demo.mandale.app", "Clave-de-prueba-123")
        e2 = self.evaluar({**ROSA, "interpretacion": r["interpretacion"]})
        self.assertNotIn("IA", [s["codigo"] for s in e2["evaluacion"]["riesgo"]["senales"]])

    def test_paises(self, _h):
        r = self.c.get("/api/paises")
        self.assertEqual(len(r.json()), 6)
        self.assertEqual(r.json()[0]["estado_red"], "ok")
