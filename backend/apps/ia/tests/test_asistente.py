"""Asistente de la PWA (§9.4): respaldo local, validación del borrador y salvaguardas sobre la respuesta de la IA."""
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.cuentas.management.commands.cargar_semilla import Command

EMAIL = "valeria@demo.mandale.test"
CLAVE = "Clave-de-prueba-123"
RUTA = "/api/ia/asistente"
VACIO = {"herramienta": None, "pantalla": None, "texto_estafa": None, "envio": None}


@override_settings(INTEGRACIONES_OFFLINE=True, GEMINI_API_KEY=None, TELEGRAM_TOKEN=None,
                   SERVICE_KEY="clave-servicio", DEMO_PASSWORD=CLAVE)
class AsistenteTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        Command()._accesos(Path(settings.SEMILLA_PATH) / "usuario.csv")

    def setUp(self):
        cache.clear()
        self.app = APIClient()
        r = self.app.post("/api/auth/token", {"email": EMAIL, "password": CLAVE}, format="json",
                          HTTP_X_REQUESTED_WITH="mandale-pwa")
        self.app.credentials(HTTP_AUTHORIZATION="Bearer " + r.json()["access"])
        self.historial = []

    def decir(self, texto, borrador=None):
        self.historial.append({"rol": "persona", "texto": texto})
        r = self.app.post(RUTA, {"mensajes": self.historial, "borrador": borrador}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        datos = r.json()
        self.historial.append({"rol": "asistente", "texto": datos["respuesta"] or "…"})
        return datos

    def mama_colombia(self):
        r = self.app.post("/api/destinatarios", {"nombre": "Mamá Colombia", "pais": "CO", "metodo": "billetera",
                                                 "identificador": "@mamacol"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["id"]

    def test_permisos_y_validacion(self):
        self.assertEqual(APIClient().post(RUTA, {}, format="json").status_code, 401)
        bot = APIClient()
        bot.credentials(HTTP_X_SERVICE_KEY="clave-servicio")
        self.assertEqual(bot.post(RUTA, {"mensajes": [{"rol": "persona", "texto": "hola"}]}, format="json").status_code, 403)
        r = self.app.post(RUTA, {"mensajes": [{"rol": "asistente", "texto": "hola"}]}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_moneda_de_otro_pais_cambia_el_contacto(self):
        """El caso del bucle: "200 mil a mama" y luego "es en COP" → Mamá Colombia en COP, sin volver a preguntar."""
        colombia = self.mama_colombia()
        r = self.decir("quiero enviar 200 mil a mama")
        self.assertEqual(r["accion"]["tipo"], "envio")
        self.assertEqual(r["borrador"]["monto"], 200000)
        # "mama" coincide exacto con el contacto "Mamá" (Bolivia): falta la moneda.
        self.assertEqual(r["borrador"]["nombre"], "Mamá")
        self.assertEqual(r["faltan"], ["moneda"])
        self.assertIn("BOB", r["respuesta"])
        r = self.decir("es en COP", r["borrador"])
        self.assertEqual(r["faltan"], [])
        self.assertEqual((r["borrador"]["destinatario_id"], r["borrador"]["pais"], r["borrador"]["moneda"]),
                         (colombia, "CO", "COP"))

    def test_respaldo_local_pide_un_dato_a_la_vez(self):
        r = self.decir("mandale 150 a carlos")
        self.assertEqual(r["fuente"], "local")
        self.assertEqual(r["borrador"]["nombre"], "Carlos")
        self.assertEqual(r["borrador"]["pais"], "PE")
        self.assertEqual(r["faltan"], ["moneda"])
        self.assertIn("PEN", r["respuesta"])
        r = self.decir("dólares", r["borrador"])
        self.assertEqual(r["faltan"], [])
        self.assertEqual(r["borrador"]["moneda"], "USD")

    def test_consultas_y_ayuda_locales(self):
        self.assertEqual(self.decir("¿cuál es mi saldo?")["accion"], {"tipo": "consulta", "herramienta": "saldo",
                                                                     "parametros": {}})
        r = self.decir("¿cuánto le mandé a mi mamá este año?")
        self.assertEqual(r["accion"]["herramienta"], "por_destinatario")
        self.assertEqual(r["accion"]["parametros"]["destinatario"], "Mama")
        self.assertEqual(self.decir("hola")["accion"]["tipo"], "ninguna")

    def test_la_ia_no_inventa_contactos_cuentas_ni_cifras(self):
        envio = {"monto": 100, "moneda": "USD", "pais": "BO", "destinatario_id": "00000000-0000-4000-8000-000000000000",
                 "nombre": "Juan", "clave": "70000000", "proposito": None}
        ia = {**VACIO, "accion": "envio", "respuesta": "Listo", "envio": envio}
        with patch("apps.ia.gemini_cliente.generar_json", return_value=ia):
            r = self.decir("mandale 100 dólares a Juan en Bolivia")
        self.assertIsNone(r["borrador"]["destinatario_id"])  # no es un contacto de Valeria
        self.assertIsNone(r["borrador"]["clave"])  # la cuenta no está en lo que escribió
        self.assertEqual(r["faltan"], ["destinatario"])
        self.historial = []
        supuesta = {**VACIO, "accion": "envio", "respuesta": "Listo", "envio": {
            "monto": 200000, "moneda": "BOB", "pais": "BO", "destinatario_id": None, "nombre": "Mamá", "clave": None,
            "proposito": None}}
        with patch("apps.ia.gemini_cliente.generar_json", return_value=supuesta):
            r = self.decir("quiero enviar 200 mil a mama")
        self.assertIsNone(r["borrador"]["moneda"])  # no la nombró: se pregunta, no se supone
        self.assertEqual(r["faltan"], ["moneda"])
        consulta = {**VACIO, "accion": "consulta", "herramienta": "saldo", "respuesta": "Tienes 9.999 USD"}
        with patch("apps.ia.gemini_cliente.generar_json", return_value=consulta):
            r = self.decir("¿cuánto tengo?")
        self.assertEqual(r["accion"]["herramienta"], "saldo")
        self.assertIsNone(r["respuesta"])  # la cifra inventada se descarta; la app muestra la real

    def test_mensaje_sospechoso_pegado_no_es_un_envio(self):
        r = self.decir("me llegó este mensaje: quedaste seleccionada, deposita 20 dólares para activar tu cuenta y gana 500 al día")
        self.assertEqual(r["accion"]["tipo"], "estafa")
        self.assertIsNotNone(r["accion"]["texto"])
        self.assertIn("estafa", r["respuesta"].lower())

    def test_pedir_estafa_pasa_el_texto_pegado(self):
        r = self.decir("¿esto es estafa? Me escribió un reclutador: deposita 20 dólares y te devolvemos 40")
        self.assertEqual(r["accion"]["tipo"], "estafa")
        self.assertIsNotNone(r["accion"]["texto"])

    def test_senal_de_estafa_en_el_pedido(self):
        r = self.decir("mamá, cambié de número, mándame 300 dólares urgente a este nuevo celular 71234567 en Bolivia")
        self.assertEqual(r["accion"]["tipo"], "envio")
        self.assertIsNotNone(r["senal"])
