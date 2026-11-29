"""A3 (backend/PLAN.md): el límite "auth" (5 por minuto) cuenta por IP real del cliente.

Caddy es el único proxy delante de Django (NUM_PROXIES = 1): la IP real es la ÚLTIMA de X-Forwarded-For, la que
agrega el proxy. Lo que el cliente ponga antes en el encabezado no cuenta (si no, cambiarla evade el límite).
Sin base de datos de por medio: el login falla con credenciales inválidas (401) hasta que el límite responde 429.
"""
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

ORIGEN = {"HTTP_X_REQUESTED_WITH": "mandale-pwa"}
DATOS = {"email": "nadie@demo.mandale.test", "password": "incorrecta-123456"}


class LimitePorIpTest(TestCase):
    def setUp(self):
        cache.clear()
        self.c = APIClient()

    def intento(self, xff):
        return self.c.post("/api/auth/token", DATOS, format="json", HTTP_X_FORWARDED_FOR=xff, **ORIGEN).status_code

    def test_misma_ip_sexto_intento_429(self):
        self.assertEqual([self.intento("203.0.113.7") for _ in range(5)], [401] * 5)
        self.assertEqual(self.intento("203.0.113.7"), 429)

    def test_ip_distinta_no_comparte_el_limite(self):
        for _ in range(6):
            self.intento("203.0.113.7")
        self.assertEqual(self.intento("198.51.100.9"), 401)

    def test_ip_falsificada_por_el_cliente_no_evade_el_limite(self):
        """El cliente antepone una IP distinta en cada intento; el proxy agrega la real (203.0.113.7) al final."""
        codigos = [self.intento(f"10.0.0.{i}, 203.0.113.7") for i in range(6)]
        self.assertEqual(codigos, [401] * 5 + [429])
