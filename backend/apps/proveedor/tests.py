"""Integraciones externas con HTTP simulado: nunca se llama a la red en las pruebas."""
import time
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings

from apps.envios.dominio.destinatario import verificar
from apps.proveedor import tasas, titulares
from apps.proveedor.integraciones import bancos, feriados, mercado
from apps.proveedor.integraciones.http import ServicioNoDisponible, obtener_json
from apps.proveedor.models import RegistroTitular, TasaRegistrada

AHORA = time.time()
CRIPTOYA = {
    "a": {"ask": 1750, "totalAsk": 1760, "bid": 1730, "totalBid": 1720, "time": AHORA},
    "b": {"ask": 1745, "totalAsk": 1755, "bid": 1735, "totalBid": 1728, "time": AHORA},
    "c": {"ask": 1748, "totalAsk": 1758, "bid": 1738, "totalBid": 1725, "time": AHORA},
    "fuera_de_mercado": {"ask": 2100, "totalAsk": 2110, "bid": 2050, "totalBid": 2040, "time": AHORA},
    "viejo": {"ask": 1500, "totalAsk": 1510, "bid": 1490, "totalBid": 1480, "time": AHORA - 7 * 3600},
    "sin_precio": {"ask": 0, "totalAsk": 0, "bid": 0, "totalBid": 0, "time": AHORA},
}
ERAPI = {"result": "success", "time_last_update_unix": int(AHORA), "rates": {"ARS": 1600.5, "BRL": 5.58, "MXN": 19.6, "COP": 3570, "PEN": 3.46, "CLP": 1040}}


def red_simulada(respuestas: dict):
    """obtener_json falso: devuelve según la URL, o falla si la URL no está en el diccionario."""

    def _get(url, params=None):
        for clave, valor in respuestas.items():
            if clave in url:
                if isinstance(valor, Exception):
                    raise valor
                return valor
        raise ServicioNoDisponible(f"sin red en pruebas: {url}")

    return _get


class MercadoTest(TestCase):
    def setUp(self):
        cache.clear()

    def test_criptoya_descarta_fuera_de_mercado_viejos_y_vacios(self):
        r = mercado.resumir_criptoya(CRIPTOYA, ahora=AHORA)
        self.assertEqual(r["mejor"], "b")
        self.assertEqual(r["exchanges"], 3)
        self.assertLessEqual(Decimal(r["conversion"]), Decimal(r["referencia"]))

    @patch("apps.proveedor.integraciones.mercado.obtener_json", side_effect=red_simulada({"criptoya": CRIPTOYA}))
    def test_tasa_en_vivo_se_registra(self, _m):
        t = tasas.obtener_tasa("ARS")
        self.assertTrue(t.en_vivo)
        self.assertIn("CriptoYa", t.fuente)
        self.assertEqual(TasaRegistrada.objects.filter(moneda="ARS").count(), 1)
        tasas.obtener_tasa("ARS")  # segunda vez: sale de la caché, no se vuelve a registrar
        self.assertEqual(TasaRegistrada.objects.filter(moneda="ARS").count(), 1)

    @patch("apps.proveedor.integraciones.mercado.obtener_json", side_effect=red_simulada({"open.er-api": ERAPI}))
    def test_si_criptoya_cae_usa_referencia(self, _m):
        t = tasas.obtener_tasa("BRL")
        self.assertEqual(t.referencia, Decimal("5.58"))
        self.assertEqual(t.conversion, Decimal("5.58") * Decimal("0.99"))
        self.assertIn("ExchangeRate-API", t.fuente)

    @patch("apps.proveedor.integraciones.mercado.obtener_json", side_effect=red_simulada({}))
    def test_sin_red_usa_ultima_guardada_y_luego_respaldo(self, _m):
        self.assertEqual(tasas.obtener_tasa("MXN").fuente, "Valor de respaldo")
        TasaRegistrada.objects.create(moneda="MXN", referencia=Decimal("19.5"), conversion=Decimal("19.4"), fuente="CriptoYa")
        t = tasas.obtener_tasa("MXN")
        self.assertFalse(t.en_vivo)
        self.assertEqual(t.referencia, Decimal("19.5"))

    def test_ultimo_valor_bueno_si_el_servicio_cae(self):
        with patch("apps.proveedor.integraciones.mercado.obtener_json", side_effect=red_simulada({"criptoya": CRIPTOYA})):
            self.assertTrue(mercado.usdc("ARS")[1])
        cache.delete("ext:criptoya:ARS")  # vence el valor fresco
        with patch("apps.proveedor.integraciones.mercado.obtener_json", side_effect=red_simulada({})):
            datos, fresco = mercado.usdc("ARS")
        self.assertFalse(fresco)
        self.assertEqual(datos["mejor"], "b")

    @override_settings(INTEGRACIONES_OFFLINE=True)
    def test_modo_offline_no_sale_a_la_red(self):
        with patch("apps.proveedor.integraciones.http.httpx.get") as get:
            with self.assertRaises(ServicioNoDisponible):
                obtener_json("https://example.com")
            get.assert_not_called()


class BancosYFeriadosTest(TestCase):
    def setUp(self):
        cache.clear()

    def test_banco_por_codigo(self):
        self.assertEqual(bancos.banco_por_clave("AR", "CBU", "2850731800004815162348"), "Banco Macro")
        self.assertEqual(bancos.banco_por_clave("MX", "CLABE", "012180015593621844"), "BBVA México")
        self.assertEqual(bancos.banco_por_clave("AR", "CVU", "0000003100047213569128"), "Billetera virtual (CVU)")
        self.assertIsNone(bancos.banco_por_clave("MX", "CLABE", "999180015593621844"))

    @patch("apps.proveedor.integraciones.bancos.obtener_json", side_effect=red_simulada({
        "cnpj/v1/00000000000191": {"razao_social": "BANCO DO BRASIL SA", "descricao_situacao_cadastral": "ATIVA", "uf": "DF"},
    }))
    def test_titular_de_clave_cnpj(self, _m):
        t = titulares.buscar_titular("BR", "00000000000191")
        self.assertEqual(t.nombre, "Banco Do Brasil Sa")
        self.assertIn("Receita Federal", t.institucion)

    @patch("apps.proveedor.integraciones.bancos.obtener_json", side_effect=red_simulada({}))
    def test_cnpj_sin_servicio_no_rompe(self, _m):
        self.assertIsNone(titulares.buscar_titular("BR", "00000000000191"))

    def test_sugerencias_de_typo_no_llaman_a_terceros(self):
        RegistroTitular.objects.create(pais="BR", clave="11222333000181", titular="Empresa Sandbox", institucion="Sandbox")
        with patch("apps.proveedor.integraciones.bancos.obtener_json") as red:
            r = verificar("BR", "11222333000182", "", titulares.buscar_titular, titulares.buscar_usuario, titulares.buscar_en_registro)
        red.assert_not_called()
        self.assertEqual(r.sugerencia["clave"], "11222333000181")

    @patch("apps.proveedor.integraciones.feriados.obtener_json", side_effect=red_simulada({
        "2026/AR": [{"date": "2026-12-25", "global": True}, {"date": "2026-12-08", "global": True}],
    }))
    def test_dias_habiles_con_feriados(self, _m):
        # mié 23 → jue 24, (vie 25 feriado), lun 28, mar 29
        self.assertEqual(feriados.sumar_dias_habiles("AR", date(2026, 12, 23), 3), date(2026, 12, 29))

    @patch("apps.proveedor.integraciones.feriados.obtener_json", side_effect=red_simulada({}))
    def test_sin_feriados_salta_solo_fines_de_semana(self, _m):
        self.assertEqual(feriados.sumar_dias_habiles("CL", date(2026, 12, 23), 3), date(2026, 12, 28))
