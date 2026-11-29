"""Contrato HTTP sobre PostgreSQL con la semilla del runner y servicios externos simulados."""
import json
import hashlib
import uuid
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.cuentas.management.commands.cargar_semilla import Command
from apps.operaciones.models import Asiento
from apps.telegram.models import TokenVinculacion

EMAIL = "valeria@demo.mandale.test"
CLAVE = "Clave-de-prueba-123"
ORIGEN = {"HTTP_X_REQUESTED_WITH": "mandale-pwa"}


@override_settings(INTEGRACIONES_OFFLINE=True, GEMINI_API_KEY=None, TELEGRAM_TOKEN=None,
                   SERVICE_KEY="clave-servicio", DEMO_PASSWORD=CLAVE)
class FlujosTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        Command()._accesos(Path(settings.SEMILLA_PATH) / "usuario.csv")

    def setUp(self):
        cache.clear()
        self.app = APIClient()
        self.bot = APIClient()
        self.bot.credentials(HTTP_X_SERVICE_KEY="clave-servicio")
        self.login = self.app.post("/api/auth/token", {"email": EMAIL, "password": CLAVE}, format="json", **ORIGEN)
        self.assertEqual(self.login.status_code, 200, self.login.content)
        self.app.credentials(HTTP_AUTHORIZATION="Bearer " + self.login.json()["access"])
        self.mama = next(d["id"] for d in self.app.get("/api/destinatarios").json()["destinatarios"] if d["nombre"] == "Mamá")

    def post(self, url, datos=None, status=200):
        respuesta = self.app.post("/api/" + url, datos or {}, format="json")
        self.assertEqual(respuesta.status_code, status, respuesta.content)
        return respuesta.json()

    def test_mensaje_prepara_borrador_sin_operar(self):
        from apps.cuentas.models import Destinatario
        from apps.operaciones.models import Operacion

        ruta = "/api/ia/interpretar-envio"
        pedido = {"texto": "Envíame 450 mil pesos a Colombia, mi llave es @maria"}
        antes = (Operacion.objects.count(), Destinatario.objects.count(), Asiento.objects.count())
        self.assertEqual(APIClient().post(ruta, pedido).status_code, 401)
        self.assertEqual(self.bot.post(ruta, pedido).status_code, 403)
        self.assertEqual(self.app.post(ruta, {"texto": " "}).status_code, 400)
        respuesta = self.app.post(ruta, pedido).json()
        self.assertEqual(respuesta["fuente"], "local")
        datos = respuesta["datos"]
        self.assertEqual((datos["monto"], datos["moneda"], datos["pais"], datos["clave"]),
                         (450000, "COP", "CO", "@maria"))
        self.assertIsNone(datos["nombre"])
        incompleto = self.app.post(ruta, {"texto": "Envíame 200 urgente"}).json()
        self.assertIsNone(incompleto["datos"]["moneda"])
        self.assertIsNotNone(incompleto["senal"])
        self.assertEqual(antes, (Operacion.objects.count(), Destinatario.objects.count(), Asiento.objects.count()))

    def test_sesion(self):
        cookie = settings.REFRESH_COOKIE["key"]
        primero = self.login.cookies[cookie].value
        self.assertTrue(self.login.cookies[cookie]["httponly"])
        self.assertTrue(self.login.cookies[cookie]["secure"])
        self.assertNotIn("refresh", self.login.json())
        self.assertEqual(self.app.get("/api/me").json()["email"], EMAIL)
        self.assertEqual(self.app.post("/api/auth/token/renovar").status_code, 403)
        r = self.app.post("/api/auth/token/renovar", **ORIGEN)
        self.assertEqual(r.status_code, 200)
        repetido = APIClient()
        repetido.cookies[cookie] = primero
        self.assertEqual(repetido.post("/api/auth/token/renovar", **ORIGEN).json()["error"], "sesion_expirada")
        self.assertEqual(self.app.post("/api/auth/salir", **ORIGEN).status_code, 204)

    def test_gestion(self):
        get = lambda ruta: self.app.get("/api/me/" + ruta).json()
        self.assertEqual(get("saldo")["total_usd"], 3105.36)
        self.assertEqual(get("resumen?mes=2026-11")["gastado"], 610)
        self.assertGreater(get("resumen?mes=2026-11")["ahorro_banco_usd"], 0)
        self.assertEqual(get("por-destinatario?anio=2026&destinatario=Mamá")["total_usd"], 2200)
        self.assertEqual(get("gasto-por-categoria?mes=2026-11")["total"], 1010)
        self.assertEqual(get("rendimiento")["diferencia_pct"], 21.95)
        self.assertEqual(len(get("alertas")["alertas"][0]["operaciones"]), 2)
        pagina = get("movimientos?desde=2026-11-01&limite=1")
        movimiento = pagina["movimientos"][0]
        self.assertIn("contraparte_id", movimiento)
        self.assertIn("monto_destino", movimiento)
        self.assertIn("moneda_destino", movimiento)
        self.assertIn("ruta", movimiento)
        self.assertIn("operacion_padre_id", movimiento)
        envio = get("movimientos?tipo=envio&limite=1")["movimientos"][0]
        self.assertIsNotNone(envio["monto_destino"])
        self.assertIn(envio["moneda_destino"], ("BOB", "PEN"))
        segunda = get("movimientos?limite=1&cursor=" + pagina["siguiente_cursor"])
        self.assertNotEqual(pagina["movimientos"][0]["id"], segunda["movimientos"][0]["id"])

    def test_envio(self):
        cot = self.post("envios/cotizar", {"destinatario_id": self.mama, "monto": 200})
        self.assertEqual(cot["referencia_banco_tradicional"]["costo_usd"], 21)
        self.assertEqual(cot["rutas"][0]["total_debitado_usd"], 200.5)
        clave = {"clave_idempotencia": "primer-envio"}
        datos = {"destinatario_id": self.mama, "monto_usd": 200, **clave}
        op = self.post("envios/evaluar", datos, 201)
        self.assertEqual(op["riesgo"]["puntaje"], 0)
        self.assertEqual(op["resumen"]["total_debitado_usd"], 200.5)
        self.assertEqual(op["resumen"]["ahorro_banco_usd"], 17.5)  # 21 − costo total 3,50 (antes 21 − comisión 0,50)
        self.assertEqual(op["clave_idempotencia"], "primer-envio")
        self.assertEqual(self.post("envios/evaluar", datos, 201)["operacion_id"], op["operacion_id"])
        url = f"envios/{op['operacion_id']}/confirmar"
        self.assertEqual(self.post(url, clave)["saldos"]["USD"], 1741)
        self.assertEqual(self.post(url, clave)["estado"], "completada")
        self.assertEqual(Asiento.objects.filter(operacion_id=op["operacion_id"]).count(), 1)
        # D2: no hay endpoint de reinicio
        self.assertEqual(self.bot.post("/api/demo/reiniciar").status_code, 404)

    def test_riesgo_alto_parcial_y_pausa(self):
        nuevo = self.post("destinatarios", {"nombre": "Contacto nuevo", "pais": "PE", "metodo": "qr",
                                            "identificador": "qr-de-prueba"}, 201)
        datos = {"destinatario_id": nuevo["id"], "monto_usd": 800, "clave_idempotencia": "alto",
                 "senales": {"pego_cuenta": True, "cambios_pestana": 3}}
        r = self.app.post("/api/envios/evaluar", datos, format="json", HTTP_X_DISPOSITIVO="navegador-nuevo")
        self.assertEqual(r.status_code, 201, r.content)
        op = r.json()
        self.assertEqual(op["riesgo"]["nivel"], "alto")
        self.assertIn("Estás usando un dispositivo que no reconocemos.", op["riesgo"]["senales"])
        url = "envios/" + op["operacion_id"] + "/"
        self.assertEqual(self.post(url + "esperar")["estado"], "pausada")
        pausados = self.app.get("/api/envios?estado=pausada").json()["resultados"]
        self.assertEqual([(p["id"], p["nivel"], p["monto_origen"]) for p in pausados], [(op["operacion_id"], "alto", 800)])
        self.assertEqual(pausados[0]["destinatario"]["alias"], "Contacto nuevo")
        self.assertEqual(self.app.get("/api/envios?estado=pendiente").json()["error"], "datos_invalidos")
        self.assertEqual(self.post(url + "confirmar", {"clave_idempotencia": "alto"}, 409)["error"], "en_pausa")
        parte = {"monto_usd": 100, "clave_idempotencia": "parte"}
        r = self.post(url + "parcial", parte)
        self.assertEqual(r["resto"]["monto_usd"], 700)
        self.assertEqual(self.post(url + "parcial", parte), r)
        self.assertEqual(self.post(url + "cancelar")["estado"], "cancelada")

    def test_recarga_y_proposito(self):
        datos = {"destinatario_id": self.mama, "monto_usd": 2000, "recargar": True,
                 "senales": {"cambios_pestana": 3}, "clave_idempotencia": "con-recarga"}
        op = self.post("envios/evaluar", datos, 201)
        url = "envios/" + op["operacion_id"] + "/"
        clave = {"clave_idempotencia": datos["clave_idempotencia"]}
        self.assertEqual(self.post(url + "confirmar", clave, 409)["error"], "falta_proposito")
        self.post(url + "proposito", {"proposito": "familia"})
        r = self.post(url + "confirmar", clave)
        self.assertEqual(r["recarga"]["usd"], 59)
        self.assertEqual(r["saldos"]["USD"], 0)
        self.assertEqual(self.post("envios/evaluar", {**datos, "recargar": False}, 409)["error"], "clave_repetida_otros_datos")

    def test_dispositivos_lista_y_revoca(self):
        from apps.cuentas.models import Dispositivo, Usuario

        usuario = Usuario.objects.get(email=EMAIL)
        disp = Dispositivo.objects.create(
            usuario=usuario, huella_hash=hashlib.sha256(b"device-test").hexdigest(),
            etiqueta="Teléfono de prueba", confiable=True)
        lista = self.app.get("/api/me/dispositivos", HTTP_X_DISPOSITIVO="device-test")
        self.assertEqual(lista.status_code, 200, lista.content)
        actual = [d for d in lista.json()["dispositivos"] if d["actual"]]
        self.assertEqual([d["id"] for d in actual], [str(disp.id)])
        self.assertTrue(actual[0]["confiable"])

        revoca = self.app.post(f"/api/me/dispositivos/{disp.id}/revocar")
        self.assertEqual(revoca.status_code, 200, revoca.content)
        self.assertFalse(revoca.json()["confiable"])
        despues = self.app.get("/api/me/dispositivos", HTTP_X_DISPOSITIVO="device-test").json()["dispositivos"]
        self.assertFalse(next(d for d in despues if d["id"] == str(disp.id))["confiable"])

        self.assertEqual(self.app.post(f"/api/me/dispositivos/{uuid.uuid4()}/revocar").status_code, 404)
        self.assertEqual(APIClient().get("/api/me/dispositivos").status_code, 401)

    def test_telegram_e_ia(self):
        self.assertFalse(self.app.get("/api/telegram/estado").json()["vinculado"])
        self.assertEqual(self.bot.post("/api/telegram/vincular").status_code, 403)
        self.assertEqual(self.bot.get("/api/me/saldo").json()["error"], "no_vinculado")
        enlace = self.post("telegram/vincular", status=201)
        self.assertEqual(set(enlace), {"enlace", "expira_en"})
        token = parse_qs(urlparse(enlace["enlace"]).query)["start"][0]
        confirmar = lambda valor: self.bot.post("/api/telegram/confirmar", {"token": valor, "chat_id": 555})
        self.assertEqual(confirmar("incorrecto").json()["error"], "token_invalido")
        self.assertTrue(confirmar(token).json()["vinculado"])
        self.assertEqual(confirmar(token).json()["error"], "token_usado")
        self.assertTrue(self.app.get("/api/telegram/estado").json()["vinculado"])
        self.bot.credentials(HTTP_X_SERVICE_KEY="clave-servicio", HTTP_X_CHAT_ID="555")
        self.assertEqual(self.bot.get("/api/me").json()["email"], EMAIL)
        self.assertEqual(self.bot.post("/api/envios/evaluar").status_code, 403)
        with patch("apps.ia.gemini_cliente.generar_json", return_value={"herramienta": "saldo"}):
            self.assertEqual(self.bot.post("/api/ia/interpretar", {"texto": "saldo"}).json()["herramienta"], "saldo")
        with patch("apps.ia.gemini_cliente.generar_json", return_value={"herramienta": "saldo"}):
            self.assertEqual(self.post("ia/interpretar", {"texto": "saldo"})["herramienta"], "saldo")
        self.assertTrue(self.bot.post("/api/telegram/desvincular").json()["desvinculado"])
        self.assertEqual(self.bot.post("/api/ia/interpretar", {"texto": "saldo"}).json()["error"], "no_vinculado")
        r = self.bot.post("/api/ia/analizar-estafa", {"texto": "hola"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["veredicto"], "sin_senales")
        self.assertEqual(r.json()["fuente"], "local")
        enlace = self.post("telegram/vincular", status=201)
        antes = timezone.now() - timedelta(minutes=11)  # ck_token_vigencia: expira_en > creado_en
        TokenVinculacion.objects.update(creado_en=antes, expira_en=antes + timedelta(minutes=10))
        self.assertEqual(confirmar(parse_qs(urlparse(enlace["enlace"]).query)["start"][0]).json()["error"], "token_vencido")


# --- M3 de docs/PLAN_MULTIMONEDA.md: enviar desde cualquier cuenta ---------------------------------
# Tasas de la semilla (v_tasa_vigente): ARS 1400, BOB 6.96. Comisión QR 0,50 USD = 700 ARS.
D = Decimal


@override_settings(INTEGRACIONES_OFFLINE=True, GEMINI_API_KEY=None, TELEGRAM_TOKEN=None,
                   SERVICE_KEY="clave-servicio", DEMO_PASSWORD=CLAVE, PAUSA_RIESGO_ALTO_SEGUNDOS=0)
class MultimonedaTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        Command()._accesos(Path(settings.SEMILLA_PATH) / "usuario.csv")

    def setUp(self):
        cache.clear()
        self.app = APIClient()
        login = self.app.post("/api/auth/token", {"email": EMAIL, "password": CLAVE}, format="json", **ORIGEN)
        self.assertEqual(login.status_code, 200, login.content)
        self.app.credentials(HTTP_AUTHORIZATION="Bearer " + login.json()["access"])
        self.mama = next(d["id"] for d in self.app.get("/api/destinatarios").json()["destinatarios"] if d["nombre"] == "Mamá")

    def leer(self, respuesta, status=200):
        self.assertEqual(respuesta.status_code, status, respuesta.content)
        return json.loads(respuesta.content, parse_float=Decimal)

    def enviar(self, url, datos=None, status=200):
        return self.leer(self.app.post("/api/" + url, datos or {}, format="json"), status)

    def hasta_confirmar(self, op, clave):
        """Lleva un envío evaluado a confirmar, sea cual sea su nivel (medio: propósito; alto: pausa de 0 s)."""
        url = "envios/" + op["operacion_id"] + "/"
        nivel = op["riesgo"]["nivel"]
        if nivel == "medio":
            self.enviar(url + "proposito", {"proposito": "familia"})
        elif nivel == "alto":
            self.enviar(url + "esperar")
        return self.app.post("/api/" + url + "confirmar", {"clave_idempotencia": clave}, format="json")

    def saldos(self):
        return {c["moneda"]: c["saldo"] for c in self.leer(self.app.get("/api/me/saldo"))["cuentas"]}

    def test_cotizar_desde_ars(self):
        c = self.enviar("envios/cotizar", {"destinatario_id": self.mama, "monto": 200000, "moneda_origen": "ARS"})
        qr = next(r for r in c["rutas"] if r["ruta"] == "dolar_digital_qr")
        self.assertEqual((c["moneda_origen"], c["monto_usd"], qr["monto_destino"], qr["comision_origen"],
                          qr["debito_origen"], qr["costo_total_usd"]),
                         ("ARS", D("142.857143"), D("979.37"), D("700"), D("200700"), D("2.64")))
        self.assertEqual(c["costo_total_usd"], {"total": D("2.64"), "comision_usd": D("0.5"), "cambio_usd": D("2.14")})
        self.assertEqual((c["saldo_origen"], c["recarga"]["necesaria"]), (D("1629400"), False))  # DM1
        # Ahorro frente al banco por ruta, calculado en el backend: referencia 15 + 3 % × 142.857143 = 19.29 − 2.64
        self.assertEqual(qr["ahorro_banco_usd"], D("16.65"))

    def test_ars_a_bob_de_punta_a_punta(self):
        datos = {"destinatario_id": self.mama, "moneda_origen": "ARS", "monto_origen": 200000,
                 "clave_idempotencia": "desde-ars"}
        op = self.enviar("envios/evaluar", datos, 201)
        self.assertEqual((op["resumen"]["moneda_origen"], op["resumen"]["monto_origen"], op["resumen"]["monto_usd"],
                          op["resumen"]["debito_origen"]), ("ARS", D("200000"), D("142.857143"), D("200700")))
        self.assertEqual(self.enviar("envios/evaluar", datos, 201)["operacion_id"], op["operacion_id"])  # idempotente
        r = self.leer(self.hasta_confirmar(op, "desde-ars"))
        self.assertEqual(r["estado"], "completada")
        self.assertEqual(self.saldos(), {"USD": D("1941.5"), "ARS": D("1428700")})  # USD sin cambios
        otra = self.leer(self.app.post(f"/api/envios/{op['operacion_id']}/confirmar",
                                       {"clave_idempotencia": "desde-ars"}, format="json"))
        self.assertEqual(otra["estado"], "completada")
        asientos = Asiento.objects.filter(operacion_id=op["operacion_id"]).select_related("cuenta")
        self.assertEqual([(a.cuenta.moneda_id, a.monto) for a in asientos], [("ARS", D("-200700"))])  # sin duplicar
        mov = self.leer(self.app.get("/api/me/movimientos?limite=1"))["movimientos"][0]
        self.assertEqual((mov["monto"], mov["moneda"]), (D("-200700"), "ARS"))  # M1

    def test_riesgo_medio_proposito_y_confirmar_desde_ars(self):
        """Responder el propósito recalcula el riesgo pero no cambia el débito: sigue siendo 200700 ARS."""
        datos = {"destinatario_id": self.mama, "moneda_origen": "ARS", "monto_origen": 200000,
                 "mensaje": "Es urgente, lo necesito hoy", "senales": {"cambios_pestana": 3},
                 "clave_idempotencia": "medio-ars"}
        op = self.enviar("envios/evaluar", datos, 201)
        self.assertEqual(op["riesgo"]["nivel"], "medio")
        url = "envios/" + op["operacion_id"] + "/"
        clave = {"clave_idempotencia": "medio-ars"}
        self.assertEqual(self.enviar(url + "confirmar", clave, 409)["error"], "falta_proposito")
        self.enviar(url + "proposito", {"proposito": "familia"})
        r = self.enviar(url + "confirmar", clave)
        self.assertEqual((r["estado"], r["moneda_origen"], r["debito_origen"]), ("completada", "ARS", D("200700")))
        self.assertEqual(self.saldos(), {"USD": D("1941.5"), "ARS": D("1428700")})
        asientos = Asiento.objects.filter(operacion_id=op["operacion_id"])
        self.assertEqual([a.monto for a in asientos], [D("-200700")])

    def test_detalle_trae_creado_en_y_vence_en(self):
        """La PWA ya no guarda envíos en localStorage: el vencimiento del pendiente (30 min, §7.1) lo da la API."""
        from datetime import datetime

        op = self.enviar("envios/evaluar", {"destinatario_id": self.mama, "monto_usd": 50,
                                            "clave_idempotencia": "vence"}, 201)
        d = self.leer(self.app.get(f"/api/envios/{op['operacion_id']}"))
        creado = datetime.fromisoformat(d["creado_en"].replace("Z", "+00:00"))
        vence = datetime.fromisoformat(d["vence_en"].replace("Z", "+00:00"))
        self.assertEqual((vence - creado).total_seconds(), 30 * 60)
        self.assertEqual(d["clave_idempotencia"], "vence")
        self.leer(self.hasta_confirmar(op, "vence"))
        self.assertNotIn("vence_en", self.leer(self.app.get(f"/api/envios/{op['operacion_id']}")))

    def test_saldo_insuficiente_en_ars(self):
        datos = {"destinatario_id": self.mama, "moneda_origen": "ARS", "monto_origen": 1629000, "recargar": True,
                 "clave_idempotencia": "sin-pesos"}
        op = self.enviar("envios/evaluar", datos, 201)
        r = self.leer(self.hasta_confirmar(op, "sin-pesos"), 409)
        self.assertEqual(r["error"], "saldo_insuficiente")
        # débito 1629700 ARS, saldo 1629400: faltan 300 ARS (≈ 0,22 USD); la recarga no aplica (DM1)
        self.assertEqual((r["detalles"]["faltan"], r["detalles"]["moneda"], r["detalles"]["faltan_usd"]),
                         (D("300"), "ARS", D("0.22")))
        self.assertEqual(self.saldos(), {"USD": D("1941.5"), "ARS": D("1629400")})

    def test_parcial_desde_ars_con_una_sola_comision(self):
        from apps.operaciones.models import Operacion

        nuevo = self.enviar("destinatarios", {"nombre": "Contacto nuevo", "pais": "PE", "metodo": "qr",
                                              "identificador": "qr-de-prueba-ars"}, 201)
        datos = {"destinatario_id": nuevo["id"], "moneda_origen": "ARS", "monto_origen": 1120000,
                 "clave_idempotencia": "alto-ars", "senales": {"pego_cuenta": True, "cambios_pestana": 3}}
        op = self.leer(self.app.post("/api/envios/evaluar", datos, format="json", HTTP_X_DISPOSITIVO="nuevo"), 201)
        self.assertEqual(op["riesgo"]["nivel"], "alto")
        url = "envios/" + op["operacion_id"] + "/"
        r = self.enviar(url + "parcial", {"monto_usd": 100, "clave_idempotencia": "parte-ars"})
        self.assertEqual((r["parcial"]["moneda_origen"], r["parcial"]["monto_origen"], r["parcial"]["monto_usd"]),
                         ("ARS", D("140000"), D("100")))
        self.assertEqual((r["resto"]["moneda_origen"], r["resto"]["monto_origen"], r["resto"]["monto_usd"]),
                         ("ARS", D("980000"), D("700")))
        self.assertEqual(self.saldos()["ARS"], D("1488700"))  # 140000 + 700 de comisión, una sola vez
        self.assertEqual(Operacion.objects.get(pk=op["operacion_id"]).comision_usd, 0)  # el resto ya no paga

    def test_sin_moneda_origen_es_como_hoy(self):
        c = self.enviar("envios/cotizar", {"destinatario_id": self.mama, "monto": 200})
        qr = next(r for r in c["rutas"] if r["ruta"] == "dolar_digital_qr")
        self.assertEqual((c["moneda_origen"], c["monto_usd"], qr["monto_destino"], qr["debito_origen"],
                          c["saldo_usd"], c["saldo_origen"]),
                         ("USD", D("200"), D("1371.12"), D("200.5"), D("1941.5"), D("1941.5")))
        op = self.enviar("envios/evaluar", {"destinatario_id": self.mama, "monto_usd": 200,
                                            "clave_idempotencia": "como-hoy"}, 201)
        self.assertEqual((op["resumen"]["moneda_origen"], op["resumen"]["debito_origen"]), ("USD", D("200.5")))
        self.assertEqual(self.leer(self.hasta_confirmar(op, "como-hoy"))["saldos"]["USD"], D("1741"))

    def test_moneda_sin_cuenta_responde_400_y_no_crea_cuentas(self):
        from apps.cuentas.models import Cuenta

        antes = Cuenta.objects.count()
        for moneda in ("BOB", "XYZ"):
            r = self.leer(self.app.post("/api/envios/cotizar", {"destinatario_id": self.mama, "monto": 100,
                                                                "moneda_origen": moneda}, format="json"), 400)
            self.assertEqual(r["error"], "datos_invalidos")
        r = self.leer(self.app.post("/api/envios/evaluar", {"destinatario_id": self.mama, "moneda_origen": "BOB",
                                                            "monto_origen": 100, "clave_idempotencia": "sin-cuenta"},
                                    format="json"), 400)
        self.assertEqual(r["error"], "datos_invalidos")
        self.assertEqual(Cuenta.objects.count(), antes)
