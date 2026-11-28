"""Segundo canal por Telegram: vinculación, confirmación de envíos riesgosos y avisos (Telegram simulado)."""
from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.cuentas.models import Usuario
from apps.envios.models import Envio
from apps.envios.tests.test_api import ESTAFA, ROSA, SEMILLA

BOT = {"HTTP_X_SERVICE_KEY": "clave-servicio"}


@override_settings(SEMILLA_PATH=SEMILLA, INTEGRACIONES_OFFLINE=True, SERVICE_KEY="clave-servicio", TELEGRAM_TOKEN="123:abc", BOT_USERNAME="MandaleBot")
@patch("apps.envios.servicios.hora_brasil", return_value=14)
@patch("apps.telegram.avisos.enviar", return_value=True)
class TelegramTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        with patch.dict("os.environ", {"DEMO_PASSWORD": "Clave-de-prueba-123"}):
            call_command("cargar_semilla", verbosity=0)

    def setUp(self):
        cache.clear()
        self.app = APIClient()
        self.app.force_authenticate(Usuario.objects.get(alias="valen").user)
        self.bot = APIClient()

    def bot_post(self, url, data, chat=555):
        return self.bot.post(url, data, format="json", HTTP_X_CHAT_ID=str(chat), **BOT)

    def vincular(self, chat=555):
        codigo = self.app.post("/api/telegram/vincular").json()["codigo"]
        return self.bot_post("/api/telegram/bot/vincular", {"codigo": codigo}, chat)

    def test_vincular_con_codigo(self, enviar, _h):
        r = self.app.post("/api/telegram/vincular").json()
        self.assertEqual(r["enlace"], f"https://t.me/MandaleBot?start={r['codigo']}")
        self.assertEqual(self.bot_post("/api/telegram/bot/vincular", {"codigo": r["codigo"]}).status_code, 200)
        self.assertEqual(Usuario.objects.get(alias="valen").telegram_chat_id, 555)
        self.assertTrue(self.app.get("/api/me").json()["telegram_vinculado"])
        # El código es de un solo uso
        self.assertEqual(self.bot_post("/api/telegram/bot/vincular", {"codigo": r["codigo"]}, chat=777).status_code, 400)

    def test_bot_sin_clave_de_servicio(self, enviar, _h):
        r = self.bot.post("/api/telegram/bot/vincular", {"codigo": "123456"}, format="json", HTTP_X_CHAT_ID="555")
        self.assertEqual(r.status_code, 403)

    def test_limite_de_intentos(self, enviar, _h):
        for _ in range(5):
            self.bot_post("/api/telegram/bot/vincular", {"codigo": "000000"})
        codigo = self.app.post("/api/telegram/vincular").json()["codigo"]
        r = self.bot_post("/api/telegram/bot/vincular", {"codigo": codigo})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Demasiados intentos", r.json()["mensaje"])

    def test_riesgo_alto_se_confirma_por_telegram(self, enviar, _h):
        self.vincular()
        with self.captureOnCommitCallbacks(execute=True):
            e = self.app.post("/api/envios/evaluar", ESTAFA, format="json").json()
        botones = enviar.call_args.args[2][0]
        self.assertTrue(botones[0]["callback_data"].startswith(f"conf:{e['id']}:"))
        token = botones[0]["callback_data"].split(":")[2]
        Envio.objects.filter(pk=e["id"]).update(pausa_hasta=timezone.now() - timedelta(seconds=1))
        url = f"/api/envios/{e['id']}/ejecutar"
        conf = {"confirmaciones": {"verifico_otro_canal": True, "acepta_riesgo": True}}
        r = self.app.post(url, conf, format="json")
        self.assertEqual(r.status_code, 428)  # las casillas de la app no alcanzan: falta Telegram
        self.assertEqual(r.json()["canal"], "telegram")
        # Otro chat no puede decidir por este usuario
        self.assertEqual(self.bot_post(f"/api/telegram/bot/envios/{e['id']}/decision", {"token": token, "decision": "confirmar"}, chat=999).status_code, 403)
        self.assertEqual(self.bot_post(f"/api/telegram/bot/envios/{e['id']}/decision", {"token": "0" * 16, "decision": "confirmar"}).status_code, 400)
        self.assertEqual(self.bot_post(f"/api/telegram/bot/envios/{e['id']}/decision", {"token": token, "decision": "confirmar"}).status_code, 200)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.app.post(url, {"confirmaciones": {"acepta_riesgo": True}}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn("Comprobante", enviar.call_args.args[1])  # aviso de envío completado

    def test_cancelar_desde_telegram(self, enviar, _h):
        self.vincular()
        with self.captureOnCommitCallbacks(execute=True):
            e = self.app.post("/api/envios/evaluar", ESTAFA, format="json").json()
        token = enviar.call_args.args[2][0][1]["callback_data"].split(":")[2]
        r = self.bot_post(f"/api/telegram/bot/envios/{e['id']}/decision", {"token": token, "decision": "cancelar"})
        self.assertEqual(r.json()["estado"], "cancelado")
        self.assertEqual(self.app.post(f"/api/envios/{e['id']}/ejecutar", {}, format="json").status_code, 409)

    def test_sin_telegram_no_se_manda_nada(self, enviar, _h):
        with self.captureOnCommitCallbacks(execute=True):
            self.app.post("/api/envios/evaluar", ROSA, format="json")
            self.app.post("/api/envios/evaluar", ESTAFA, format="json")
        enviar.assert_not_called()

    def test_saldo_desde_el_bot(self, enviar, _h):
        self.vincular()
        r = self.bot.get("/api/telegram/bot/resumen", HTTP_X_CHAT_ID="555", **BOT)
        self.assertEqual(r.json()["saldo_usd"], "1250.00")
        self.assertEqual(self.bot.get("/api/telegram/bot/resumen", HTTP_X_CHAT_ID="1", **BOT).json()["error"], "sin_vincular")
