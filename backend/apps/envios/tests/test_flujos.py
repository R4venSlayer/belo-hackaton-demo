"""Pruebas de punta a punta sobre el esquema mandale con la semilla de Valeria (ml/data/semilla).

Correr en Docker (necesita un usuario que cree la base de prueba), desde infra/:
  docker compose exec -e POSTGRES_APP_USER=mandale_admin -e POSTGRES_APP_PASSWORD=<POSTGRES_PASSWORD> \
      -e CACHE_DIR=/tmp/cache-tests app python manage.py test apps
"""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.cuentas.models import Cuenta, Destinatario
from apps.operaciones.models import Asiento, Operacion
from apps.riesgo.models import EvaluacionRiesgo
from apps.telegram.models import Notificacion, TokenVinculacion, VinculoTelegram

VALERIA = "00000000-0000-4000-8000-00000000a1e1"
CLAVE = "Clave-de-prueba-123"
MAMA = {"monto": "200", "moneda": "USD", "pais": "BO", "clave": "71234567", "nombre": "mi mamá"}
ESTAFA = {
    "monto": "400", "moneda": "USD", "pais": "AR", "clave": "2850731800004815162348", "nombre": "mi hijo",
    "texto_pedido": "Pasale 400 dólares a mi hijo",
    "mensaje_contexto": "Hola ma, soy Mateo, cambié de número. Necesito que me transfieras urgente. No le digas a papá",
}
BOT = {"HTTP_X_SERVICE_KEY": "clave-servicio"}


@override_settings(INTEGRACIONES_OFFLINE=True, GEMINI_API_KEY=None, SERVICE_KEY="clave-servicio",
                   TELEGRAM_TOKEN="123:abc", PAUSA_RIESGO_ALTO_SEGUNDOS=30)
@patch("apps.envios.servicios.hora_brasil", return_value=14)
class FlujosTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        with patch.dict("os.environ", {"DEMO_PASSWORD": CLAVE}):
            call_command("cargar_semilla", verbosity=0)

    def setUp(self):
        cache.clear()
        self.c = APIClient(enforce_csrf_checks=True)
        self.c.get("/api/auth/csrf")
        r = self.post("/api/auth/ingresar", {"email": "valeria@demo.mandale.app", "password": CLAVE})
        self.assertEqual(r.status_code, 200, r.content)

    def post(self, url, data=None):
        token = self.c.cookies["csrftoken"].value
        return self.c.post(url, data or {}, format="json", HTTP_X_CSRFTOKEN=token)

    def saldo_usd(self):
        return Cuenta.objects.get(usuario_id=VALERIA, moneda_id="USD").saldo

    def evaluar(self, datos, esperado=201):
        r = self.post("/api/envios/evaluar", datos)
        self.assertEqual(r.status_code, esperado, r.content)
        return r.json()

    # ---------- contratos del bot (bot/PLAN.md §5.2) con la semilla de Valeria ----------
    def test_resumen_noviembre(self, _h):
        r = self.c.get("/api/me/resumen?mes=2026-11").json()
        self.assertEqual(r, {"mes": "2026-11", "recibido": 2400.0, "n_recibidos": 2, "enviado": 400.0, "n_envios": 2,
                             "gastado": 610.0, "n_gastos": 9, "comisiones": 1.0})

    def test_saldo(self, _h):
        r = self.c.get("/api/me/saldo").json()
        cuentas = {c["moneda"]: c for c in r["cuentas"]}
        self.assertEqual(cuentas["USD"], {"moneda": "USD", "saldo": 1941.5})
        self.assertEqual(cuentas["ARS"]["saldo"], 1629400.0)
        self.assertIn("saldo_usd", cuentas["ARS"])
        self.assertGreater(r["total_usd"], 1941.5)

    def test_movimientos(self, _h):
        r = self.c.get("/api/me/movimientos?limite=200").json()["movimientos"]
        self.assertTrue(all({"fecha", "descripcion", "tipo", "monto_usd"} <= set(m) for m in r))
        duplicados = [m for m in r if m.get("alerta") == "cobro_duplicado"]
        self.assertEqual(len(duplicados), 2)
        self.assertEqual(duplicados[0]["tipo"], "suscripcion")
        self.assertEqual(len(self.c.get("/api/me/movimientos?limite=5").json()["movimientos"]), 5)

    def test_por_destinatario(self, _h):
        r = self.c.get("/api/me/por-destinatario?anio=2026&destinatario=Mamá").json()
        self.assertEqual(r, {"destinatario": "Mamá", "anio": 2026, "total_usd": 2200.0, "n_envios": 11, "comisiones_usd": 5.5})
        self.assertEqual(self.c.get("/api/me/por-destinatario?anio=2026&destinatario=mama").json()["total_usd"], 2200.0)
        self.assertEqual(self.c.get("/api/me/por-destinatario?anio=2026&destinatario=Nadie").status_code, 404)

    def test_rendimiento(self, _h):
        r = self.c.get("/api/me/rendimiento").json()
        self.assertEqual(r["guardado_usd"], 500.0)
        self.assertEqual(r["valor_si_pesos_ars"], 574000.0)
        self.assertEqual(r["desde"], "2026-03-01")
        self.assertEqual(r["supuesto"], "pesos sin intereses")

    # ---------- envíos ----------
    def test_envio_a_mama_reutiliza_destinatario_y_debita(self, _h):
        antes = self.saldo_usd()
        e = self.evaluar(MAMA)
        ev = e["evaluacion"]
        self.assertEqual(ev["destinatario"]["guardado"]["nombre"], "Mamá")  # mismo hash que la semilla
        self.assertEqual(Destinatario.objects.filter(usuario_id=VALERIA, nombre="Mamá").count(), 1)
        self.assertEqual(ev["recomendada"], "dolar_digital_qr")
        self.assertEqual(ev["riesgo"]["nivel"], "bajo")
        envio = e["envio"]
        self.assertEqual(envio["estado"], "pendiente")
        self.assertEqual((envio["monto_usd"], envio["comision_usd"]), ("200.000000", "0.500000"))
        r = self.post(f"/api/envios/{envio['id']}/confirmar")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["estado"], "completada")
        self.assertEqual(self.saldo_usd(), antes - Decimal("200.5"))
        a = Asiento.objects.get(operacion_id=envio["id"])
        self.assertEqual((a.monto, a.saldo_resultante), (Decimal("-200.5"), self.saldo_usd()))  # lo calculó el trigger
        self.assertEqual(EvaluacionRiesgo.objects.get(operacion_id=envio["id"]).decision, "confirmo")
        self.assertEqual(self.post(f"/api/envios/{envio['id']}/confirmar").status_code, 409)  # no se ejecuta dos veces

    def test_typo_bloquea_sin_registrar(self, _h):
        n = Operacion.objects.count()
        e = self.evaluar({"monto": "50", "moneda": "USD", "pais": "BR", "clave": "74382091613", "nombre": "Ana Souza"}, esperado=200)
        self.assertIsNone(e["envio"])
        self.assertEqual(e["evaluacion"]["destinatario"]["sugerencia"]["clave"], "74382019613")
        self.assertEqual(Operacion.objects.count(), n)

    def test_estafa_queda_en_pausa(self, _h):
        e = self.evaluar(ESTAFA)
        envio, riesgo = e["envio"], e["evaluacion"]["riesgo"]
        self.assertEqual(envio["estado"], "pausada")
        self.assertEqual(riesgo["nivel"], "alto")
        self.assertEqual(riesgo["tipo_estafa"], "falso_familiar")
        reglas = {r["regla"] for r in riesgo["reglas"]}
        self.assertTrue({"R2", "R3", "R6", "R7", "R9"} <= reglas, reglas)
        ev = EvaluacionRiesgo.objects.get(operacion_id=envio["id"])
        self.assertEqual(ev.version_reglas, "reglas-v1")
        self.assertIn("umbral_usd", ev.perfil_snapshot)
        url = f"/api/envios/{envio['id']}/confirmar"
        self.assertEqual(self.post(url).status_code, 428)
        conf = {"confirmaciones": {"verifico_otro_canal": True, "acepta_riesgo": True}}
        r = self.post(url, conf)
        self.assertEqual(r.status_code, 428)
        self.assertIsInstance(r.json()["espera_segundos"], int)
        Operacion.objects.filter(pk=envio["id"]).update(disponible_desde=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.post(url, conf).status_code, 200)

    def test_cancelar_registra_decision(self, _h):
        e = self.evaluar(ESTAFA)
        r = self.post(f"/api/envios/{e['envio']['id']}/cancelar")
        self.assertEqual(r.json()["estado"], "cancelada")
        self.assertEqual(r.json()["riesgo"]["decision"], "cancelo")

    def test_riesgo_medio_pide_proposito_y_escala_si_es_riesgoso(self, _h):
        # Destinatario nuevo en país nuevo (R2 + R3 = 25 → medio)
        e = self.evaluar({"monto": "40", "moneda": "USD", "pais": "CL", "clave": "16354872-0", "nombre": "Camila Rojas"})
        self.assertEqual(e["evaluacion"]["riesgo"]["nivel"], "medio")
        url = f"/api/envios/{e['envio']['id']}/confirmar"
        r = self.post(url)
        self.assertEqual(r.status_code, 428)
        self.assertIn("familia", r.json()["propositos"])
        r = self.post(url, {"proposito": "pedido_por_mensaje"})
        self.assertEqual(r.status_code, 428)
        self.assertEqual(Operacion.objects.get(pk=e["envio"]["id"]).estado, "pausada")

    def test_riesgo_medio_con_proposito_se_envia(self, _h):
        e = self.evaluar({"monto": "40", "moneda": "USD", "pais": "CL", "clave": "16354872-0", "nombre": "Camila Rojas"})
        r = self.post(f"/api/envios/{e['envio']['id']}/confirmar", {"proposito": "familia"})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(EvaluacionRiesgo.objects.get(operacion_id=e["envio"]["id"]).proposito, "familia")

    def test_idempotencia(self, _h):
        datos = {**MAMA, "clave_idempotencia": "toque-doble-1"}
        a = self.evaluar(datos)
        b = self.post("/api/envios/evaluar", datos).json()
        self.assertEqual(a["envio"]["id"], b["envio"]["id"])

    def test_saldo_insuficiente_no_registra(self, _h):
        e = self.evaluar({**MAMA, "monto": "5000"}, esperado=200)
        self.assertIn("SALDO_INSUFICIENTE", [b["codigo"] for b in e["evaluacion"]["bloqueos"]])

    def test_cotizacion_vencida_que_cambio(self, _h):
        e = self.evaluar(MAMA)
        Operacion.objects.filter(pk=e["envio"]["id"]).update(fecha=timezone.now() - timedelta(minutes=5), monto_usd=Decimal("150"), monto_origen=Decimal("150"))
        r = self.post(f"/api/envios/{e['envio']['id']}/confirmar")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["error"], "cotizacion_cambio")
        self.assertEqual(self.post(f"/api/envios/{e['envio']['id']}/confirmar").status_code, 200)

    def test_bolivia_en_bolivianos(self, _h):
        e = self.evaluar({"monto": "1500", "moneda": "BOB", "pais": "BO", "clave": "+591 7654 3210", "nombre": "Marcelo Quispe"})
        envio = e["envio"]
        self.assertEqual((envio["monto_destino"], envio["moneda_destino"]), ("1500.000000", "BOB"))
        self.assertEqual(e["evaluacion"]["destinatario"]["titular"], "Marcelo Quispe Choque")
        self.assertEqual(e["evaluacion"]["destinatario"]["coincidencia_nombre"], "coincide")

    def test_recarga_sandbox(self, _h):
        antes = self.saldo_usd()
        r = self.post("/api/me/recargas", {"monto": "100", "moneda": "USD"})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.saldo_usd(), antes + 100)
        self.assertEqual(self.post("/api/me/recargas", {"monto": "100", "moneda": "BRL"}).status_code, 400)

    # ---------- Telegram (bot/PLAN.md §5.1) ----------
    def bot(self, metodo, url, chat=555, **datos):
        cliente = APIClient()
        return getattr(cliente, metodo)(url, datos or None, format="json", HTTP_X_CHAT_ID=str(chat), **BOT)

    def vincular(self, chat=555):
        token = self.post("/api/telegram/vincular").json()["token"]
        return token, self.bot("post", "/api/telegram/confirmar", chat, token=token, chat_id=chat)

    def test_vinculacion_y_consultas_del_bot(self, _h):
        self.assertEqual(self.bot("get", "/api/me/saldo").json()["error"], "no_vinculado")
        token, r = self.vincular()
        self.assertEqual(r.json(), {"vinculado": True, "nombre": "Valeria"})
        self.assertEqual(TokenVinculacion.objects.filter(usado_en__isnull=False).count(), 1)
        self.assertEqual(self.bot("get", "/api/me/resumen?mes=2026-11").json()["enviado"], 400.0)
        self.assertEqual(self.bot("post", "/api/telegram/confirmar", token=token, chat_id=555).json()["error"], "token_usado")
        self.assertEqual(self.bot("post", "/api/telegram/confirmar", token="x", chat_id=555).json()["error"], "token_invalido")
        self.assertEqual(self.bot("post", "/api/telegram/desvincular").json(), {"desvinculado": True})
        self.assertEqual(self.bot("get", "/api/me/saldo").status_code, 403)

    def test_token_vencido(self, _h):
        token = self.post("/api/telegram/vincular").json()["token"]
        TokenVinculacion.objects.update(expira_en=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.bot("post", "/api/telegram/confirmar", token=token, chat_id=555).json()["error"], "token_vencido")

    def test_clave_de_servicio_invalida(self, _h):
        r = APIClient().get("/api/me/saldo", HTTP_X_SERVICE_KEY="mala", HTTP_X_CHAT_ID="555")
        self.assertEqual(r.status_code, 403)

    @patch("apps.telegram.avisos.enviar", return_value=True)
    def test_aviso_de_envio_entregado(self, enviar, _h):
        self.vincular()
        e = self.evaluar(MAMA)
        with self.captureOnCommitCallbacks(execute=True):
            self.post(f"/api/envios/{e['envio']['id']}/confirmar")
        texto = enviar.call_args.args[1]
        self.assertTrue(texto.startswith("Tu envío a Mamá fue entregado: recibió "), texto)
        self.assertTrue(texto.endswith(" BOB."))
        self.assertEqual(Notificacion.objects.get().estado, "enviada")

    def test_analizar_estafa_sin_vincular(self, _h):
        r = self.bot("post", "/api/ia/analizar-estafa", texto="¡Quedaste seleccionada! Paga hoy 200 USD por el kit de bienvenida, hay más candidatos esperando")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["veredicto"], "probable_estafa")
        self.assertEqual(r.json()["tipo"], "falso_reclutador")

    def test_interpretar_consulta_local(self, _h):
        self.vincular()
        r = self.bot("post", "/api/ia/interpretar", texto="¿Cuánto le mandé a mi mamá este año?").json()
        self.assertEqual(r["herramienta"], "por_destinatario")
        self.assertEqual(r["parametros"]["destinatario"].lower(), "mama")
        self.assertEqual(self.bot("post", "/api/ia/interpretar", texto="¿Qué hora es en Tokio?").json(), {"herramienta": None})


@override_settings(INTEGRACIONES_OFFLINE=True)
class RegistroTest(TestCase):
    def test_registro_crea_usuario_cuentas_y_preferencia(self):
        c = APIClient(enforce_csrf_checks=True)
        c.get("/api/auth/csrf")
        r = c.post("/api/auth/registro", {"nombre": "Ana Pérez", "email": "ana@x.com", "password": "Otra-clave-9876",
                                          "pais_residencia": "BO", "segmento": "migrante"},
                   format="json", HTTP_X_CSRFTOKEN=c.cookies["csrftoken"].value)
        self.assertEqual(r.status_code, 201, r.content)
        monedas = {x["moneda"] for x in r.json()["cuentas"]}
        self.assertEqual(monedas, {"USD", "BOB"})
        self.assertFalse(r.json()["telegram_vinculado"])
        self.assertEqual(VinculoTelegram.objects.count(), 0)
