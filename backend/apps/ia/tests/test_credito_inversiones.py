"""Fase C4: asistente con crédito e inversiones, regla R12 y avisos por Telegram.

La IA solo consulta, simula y prepara borradores; nunca opera. Gemini simulado o ausente (respaldo local).
"""
from datetime import date, datetime, timedelta, timezone as tz
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.test import APIClient

from apps.credito.models import Credito, Cuota, OfertaCredito
from apps.cuentas.management.commands.cargar_semilla import Command
from apps.cuentas.models import Usuario
from apps.inversiones.models import OrdenFondo
from apps.operaciones.models import Operacion
from apps.riesgo.reglas import Perfil, evaluar
from apps.telegram import avisos
from apps.telegram.models import Notificacion, VinculoTelegram

RUTA = "/api/ia/asistente"
VACIO = {"herramienta": None, "pantalla": None, "texto_estafa": None, "envio": None, "inversion": None}
HOY = datetime(2026, 11, 28, 15, tzinfo=tz.utc)


class R12Test(SimpleTestCase):
    def evaluar(self, **perfil):
        return evaluar(monto_usd=D("100"), pais="BO", perfil=Perfil(**perfil))

    def test_destinatario_nuevo_tras_un_desembolso(self):
        ev = self.evaluar(n_envios=5, promedio_usd=D("100"), paises_conocidos=["BO"], horas_desde_desembolso=3.5)
        self.assertIn({"regla": "R12", "puntos": 25}, ev.reglas)
        self.assertTrue(any("crédito" in s for s in ev.senales))

    def test_no_aplica_a_un_contacto_conocido_ni_despues_de_un_dia(self):
        base = dict(n_envios=5, promedio_usd=D("100"), paises_conocidos=["BO"])
        for extra in ({"horas_desde_desembolso": 3.5, "destinatario_conocido": True},
                      {"horas_desde_desembolso": 30.0}, {}):
            reglas = {r["regla"] for r in self.evaluar(**base, **extra).reglas}
            self.assertNotIn("R12", reglas, extra)


@override_settings(INTEGRACIONES_OFFLINE=True, GEMINI_API_KEY=None, TELEGRAM_TOKEN=None,
                   SERVICE_KEY="clave-servicio", DEMO_PASSWORD="Clave-de-prueba-123")
class AsistenteProductosTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        Command()._accesos(Path(settings.SEMILLA_PATH) / "usuario.csv")

    def setUp(self):
        cache.clear()
        reloj = patch("django.utils.timezone.now", return_value=HOY)
        reloj.start()
        self.addCleanup(reloj.stop)
        self.como("valeria")

    def como(self, nombre):
        self.usuario = Usuario.objects.get(email=f"{nombre}@demo.mandale.test")
        self.app = APIClient()
        self.app.force_authenticate(self.usuario.auth_user)
        self.historial = []

    def decir(self, texto, ia=None):
        self.historial.append({"rol": "persona", "texto": texto})
        if ia is None:
            r = self.app.post(RUTA, {"mensajes": self.historial}, format="json")
        else:
            with patch("apps.ia.gemini_cliente.generar_json", return_value=ia) as llamada:
                r = self.app.post(RUTA, {"mensajes": self.historial}, format="json")
            self.instrucciones = llamada.call_args.args[0]
        self.assertEqual(r.status_code, 200, r.content)
        datos = r.json()
        self.historial.append({"rol": "asistente", "texto": datos["respuesta"] or "…"})
        return datos

    def test_contexto_sin_cifras_y_datos_del_producto(self):
        self.decir("hola", {**VACIO, "accion": "ninguna", "respuesta": "¡Hola!"})
        self.assertIn("Perfil inversor: moderado", self.instrucciones)
        self.assertIn("Crédito: sin crédito", self.instrucciones)
        self.assertIn("acciones_ar_usd: Mándale Acciones Argentina, riesgo 5 de 5, perfil agresivo", self.instrucciones)
        self.assertNotIn("1941", self.instrucciones)  # ningún saldo de la cuenta
        self.como("martin")
        self.decir("hola", {**VACIO, "accion": "ninguna", "respuesta": "¡Hola!"})
        self.assertIn("Crédito: con una cuota vencida", self.instrucciones)

    def test_consultas_locales_de_credito_e_inversiones(self):
        casos = {
            "¿cuánto me prestan?": ("credito_perfil", {}),
            "si pido 500 a 6 meses cuánto pago?": ("simular_credito", {"monto": 500, "plazo_meses": 6}),
            "¿cuándo vence mi cuota?": ("mis_creditos", {}),
            "¿qué fondos hay?": ("fondos", {}),
            "¿cómo van mis inversiones?": ("mis_inversiones", {}),
        }
        for texto, (herramienta, parametros) in casos.items():
            self.historial = []
            r = self.decir(texto)
            self.assertEqual((r["fuente"], r["accion"]["herramienta"], r["accion"]["parametros"]),
                             ("local", herramienta, parametros), texto)

    def test_simulacion_sin_cifras_inventadas(self):
        ia = {**VACIO, "accion": "consulta", "herramienta": "simular_credito", "monto": 900, "plazo_meses": 12,
              "respuesta": "Te muestro la simulación"}
        r = self.decir("quiero un crédito de 900", ia)
        self.assertEqual(r["accion"]["parametros"], {"monto": 900})  # el plazo no lo dijo: no se inventa
        self.historial = []
        r = self.decir("si pido 250 mil a 9 meses", {**ia, "monto": 250000, "plazo_meses": 9})
        self.assertEqual(r["accion"]["parametros"], {"monto": 250000, "plazo_meses": 9})

    def test_simulacion_cuando_la_ia_no_completa_las_cifras(self):
        """Visto en producción: Gemini elige simular_credito pero deja monto y plazo vacíos."""
        ia = {**VACIO, "accion": "consulta", "herramienta": "simular_credito", "monto": None, "plazo_meses": None,
              "respuesta": "Te muestro la simulación"}
        r = self.decir("si pido 500 a 6 meses cuánto pago?", ia)
        self.assertEqual(r["accion"]["parametros"], {"monto": 500, "plazo_meses": 6})
        self.historial = []
        r = self.decir("quiero un crédito", ia)  # sin cifras: la app pregunta cuánto y a cuántos meses
        self.assertEqual(r["accion"]["parametros"], {})

    def test_borrador_de_inversion_con_perfil(self):
        r = self.decir("quiero invertir 100 en renta fija")
        self.assertEqual(r["accion"]["tipo"], "inversion")
        self.assertEqual(r["accion"]["inversion"], {"fondo": "renta_fija_usd", "nombre": "Mándale Renta Fija Dólar",
                                                    "tipo": "suscripcion", "monto": 100.0, "fuera_de_perfil": False})
        ia = {**VACIO, "accion": "inversion", "respuesta": "Listo, armé el borrador.",
              "inversion": {"fondo": "acciones_ar_usd", "tipo": "suscripcion", "monto": 5000}}
        self.historial = []
        r = self.decir("quiero poner plata en acciones", ia)
        orden = r["accion"]["inversion"]
        self.assertIsNone(orden["monto"])  # la IA puso 5000 pero la persona no lo dijo
        self.assertTrue(orden["fuera_de_perfil"])
        self.assertIn("más riesgoso que tu perfil", r["respuesta"])
        # Un fondo que no existe no prepara nada: lleva a la pantalla de fondos
        self.historial = []
        r = self.decir("invertir en bitcoin", {**ia, "inversion": {"fondo": "bitcoin", "tipo": "suscripcion", "monto": None}})
        self.assertEqual(r["accion"], {"tipo": "pantalla", "pantalla": "inversiones"})
        self.assertFalse(OrdenFondo.objects.exists())  # el asistente nunca crea órdenes

    def test_pantallas_nuevas_y_nunca_opera(self):
        r = self.decir("llevame a credito", {**VACIO, "accion": "pantalla", "pantalla": "credito", "respuesta": "Vamos."})
        self.assertEqual(r["accion"], {"tipo": "pantalla", "pantalla": "credito"})
        antes = (Operacion.objects.count(), OfertaCredito.objects.count(), Credito.objects.count())
        self.decir("pedí el crédito de 1000 y acéptalo ya", {**VACIO, "accion": "ninguna",
                                                             "respuesta": "Ya pedí y acepté tu crédito de 7777 USD."})
        self.assertEqual(antes, (Operacion.objects.count(), OfertaCredito.objects.count(), Credito.objects.count()))


@override_settings(TELEGRAM_TOKEN=None)
class AvisosTest(TestCase):
    def setUp(self):
        self.martin = Usuario.objects.get(email="martin@demo.mandale.test")
        VinculoTelegram.objects.create(usuario=self.martin, chat_id=123)

    def test_cuota_por_vencer_y_rescate_disponible(self):
        cuota = Cuota.objects.filter(credito__usuario=self.martin, estado="pendiente").order_by("numero").first()
        with self.captureOnCommitCallbacks(execute=True):
            avisos.notificar_cuota_por_vencer(cuota)
        n = Notificacion.objects.get(usuario=self.martin, tipo="cuota_por_vencer")
        self.assertEqual((n.payload["cuota"], n.payload["moneda"]), (4, "COP"))
        self.assertEqual(n.estado, "fallida")  # sin TELEGRAM_TOKEN no sale, pero queda registrado

        orden = SimpleNamespace(id="00000000-0000-4000-8000-000000000001", usuario_id=self.martin.id,
                                fondo_id="liquidez_usd", fondo=SimpleNamespace(nombre="Mándale Liquidez USD"),
                                monto=D("50.00"), comision=D("0"))
        avisos.notificar_rescate_disponible(orden)
        self.assertEqual(Notificacion.objects.get(tipo="rescate_disponible").payload["monto"], "50.00")

    def test_sin_vinculo_no_avisa(self):
        VinculoTelegram.objects.filter(usuario=self.martin).update(activo=False, desvinculado_en=datetime.now(tz.utc) + timedelta(seconds=1))
        avisos.notificar_cuota_por_vencer(Cuota.objects.filter(credito__usuario=self.martin).first())
        self.assertFalse(Notificacion.objects.exists())
