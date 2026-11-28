"""404 y 500 en JSON bajo /api (docs/DECISIONES.md S2). No usan la base de datos.

Correr: docker compose exec app python manage.py test apps
"""
from django.test import Client, SimpleTestCase, override_settings
from django.urls import path


def vista_que_falla(request):
    raise RuntimeError("detalle interno que no debe salir: saldo 1941.50")


urlpatterns = [
    path("api/falla", vista_que_falla),
    path("otra/falla", vista_que_falla),
]
handler404 = "apps.cuentas.errores.no_encontrado"
handler500 = "apps.cuentas.errores.error_interno"


@override_settings(DEBUG=False)
class ErroresFueraDeDRF(SimpleTestCase):
    def test_ruta_inexistente_bajo_api_responde_json(self):
        r = self.client.get("/api/no-existe")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r["Content-Type"], "application/json")
        self.assertEqual(r.json(), {"error": "no_encontrado", "mensaje": "El recurso no existe."})

    def test_ruta_inexistente_fuera_de_api_no_es_json(self):
        r = self.client.get("/no-existe")
        self.assertEqual(r.status_code, 404)
        self.assertNotIn("application/json", r["Content-Type"])

    @override_settings(ROOT_URLCONF=__name__)
    def test_excepcion_bajo_api_responde_json_sin_detalles(self):
        r = Client(raise_request_exception=False).get("/api/falla")
        self.assertEqual(r.status_code, 500)
        self.assertEqual(r.json(), {"error": "error_interno", "mensaje": "Ocurrió un error. Intenta de nuevo."})
        self.assertNotIn(b"1941", r.content)
        self.assertNotIn(b"RuntimeError", r.content)

    @override_settings(ROOT_URLCONF=__name__)
    def test_excepcion_fuera_de_api_mantiene_la_respuesta_de_django(self):
        r = Client(raise_request_exception=False).get("/otra/falla")
        self.assertEqual(r.status_code, 500)
        self.assertNotIn("application/json", r["Content-Type"])
