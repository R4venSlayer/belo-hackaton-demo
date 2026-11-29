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
from apps.referencia.models import TasaCambio

AHORA = time.time()
CRIPTOYA = {
    "a": {"ask": 1750, "totalAsk": 1760, "bid": 1730, "totalBid": 1720, "time": AHORA},
    "b": {"ask": 1745, "totalAsk": 1755, "bid": 1735, "totalBid": 1728, "time": AHORA},
    "c": {"ask": 1748, "totalAsk": 1758, "bid": 1738, "totalBid": 1725, "time": AHORA},
    "fuera_de_mercado": {"ask": 2100, "totalAsk": 2110, "bid": 2050, "totalBid": 2040, "time": AHORA},
    "viejo": {"ask": 1500, "totalAsk": 1510, "bid": 1490, "totalBid": 1480, "time": AHORA - 7 * 3600},
    "sin_precio": {"ask": 0, "totalAsk": 0, "bid": 0, "totalBid": 0, "time": AHORA},
}
ERAPI = {"result": "success", "time_last_update_unix": int(AHORA), "rates": {"ARS": 1600.5, "BRL": 5.58, "BOB": 6.96, "COP": 3570, "PEN": 3.46, "CLP": 1040}}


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

    @override_settings(TASAS_EN_VIVO=True)
    @patch("apps.proveedor.integraciones.mercado.obtener_json", side_effect=red_simulada({"criptoya": CRIPTOYA}))
    def test_tasa_en_vivo_no_se_guarda_en_tasa_cambio(self, _m):
        """A1: la tasa en vivo queda solo en la caché del proveedor; mandale.tasa_cambio no cambia."""
        antes = TasaCambio.objects.count()
        t = tasas.obtener_tasa("ARS")
        self.assertTrue(t.en_vivo)
        self.assertIn("USDT", t.fuente)
        tasas.obtener_tasa("ARS")  # segunda vez: sale de la caché
        self.assertEqual(TasaCambio.objects.count(), antes)

    @patch("apps.proveedor.integraciones.mercado.obtener_json", side_effect=red_simulada({"criptoya": CRIPTOYA}))
    def test_sin_tasas_en_vivo_usa_la_ultima_de_la_base(self, red):
        """A1 y D1: con TASAS_EN_VIVO=false (por defecto) no se consulta el mercado y la tasa es la última de la
        serie (30-11-2026, 1400 ARS), sin compararla con la fecha actual."""
        t = tasas.obtener_tasa("ARS")
        red.assert_not_called()
        self.assertFalse(t.en_vivo)
        self.assertEqual(t.referencia, Decimal("1400"))
        self.assertIn("Última tasa guardada", t.fuente)

    @override_settings(TASAS_EN_VIVO=True)
    @patch("apps.proveedor.integraciones.mercado.obtener_json", side_effect=red_simulada({"open.er-api": ERAPI}))
    def test_si_criptoya_cae_usa_referencia(self, _m):
        t = tasas.obtener_tasa("BRL")
        self.assertEqual(t.referencia, Decimal("5.58"))
        self.assertEqual(t.conversion, Decimal("5.58"))  # sin margen: el único lo aplica la cotización (M2)
        self.assertIn("ExchangeRate-API", t.fuente)

    @override_settings(TASAS_EN_VIVO=True)
    @patch("apps.proveedor.integraciones.mercado.obtener_json", side_effect=red_simulada({}))
    def test_sin_red_usa_la_tasa_vigente_de_la_base(self, _m):
        t = tasas.obtener_tasa("BOB")  # la semilla trae tasas simuladas de BOB
        self.assertFalse(t.en_vivo)
        self.assertIn("Última tasa guardada", t.fuente)
        TasaCambio.objects.filter(moneda_id="BOB").delete()
        self.assertEqual(tasas.obtener_tasa("BOB").fuente, "Valor de respaldo")

    def test_ultimo_valor_bueno_si_el_servicio_cae(self):
        with patch("apps.proveedor.integraciones.mercado.obtener_json", side_effect=red_simulada({"criptoya": CRIPTOYA})):
            self.assertTrue(mercado.usdt("ARS")[1])
        cache.delete("ext:criptoya:usdt:ARS")  # vence el valor fresco
        with patch("apps.proveedor.integraciones.mercado.obtener_json", side_effect=red_simulada({})):
            datos, fresco = mercado.usdt("ARS")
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
        self.assertEqual(bancos.banco_por_clave("AR", "CVU", "0000003100047213569128"), "Billetera virtual (CVU)")
        self.assertIsNone(bancos.banco_por_clave("AR", "CBU", "9990731800004815162348"))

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
        with patch("apps.proveedor.integraciones.bancos.obtener_json") as red:
            r = verificar("BR", "74382091613", "", titulares.buscar_titular, titulares.buscar_en_registro)
        red.assert_not_called()
        self.assertEqual(r.sugerencia["clave"], "74382019613")

    @override_settings(REDES_ESTADO="CO:degradado, BR:caido")
    def test_estado_de_redes_desde_el_entorno(self):
        self.assertEqual((titulares.estado_red("CO"), titulares.estado_red("BR"), titulares.estado_red("BO")), ("degradado", "caido", "ok"))

    @patch("apps.proveedor.integraciones.feriados.obtener_json", side_effect=red_simulada({
        "2026/AR": [{"date": "2026-12-25", "global": True}, {"date": "2026-12-08", "global": True}],
    }))
    def test_dias_habiles_con_feriados(self, _m):
        # mié 23 → jue 24, (vie 25 feriado), lun 28, mar 29
        self.assertEqual(feriados.sumar_dias_habiles("AR", date(2026, 12, 23), 3), date(2026, 12, 29))

    @patch("apps.proveedor.integraciones.feriados.obtener_json", side_effect=red_simulada({}))
    def test_sin_feriados_salta_solo_fines_de_semana(self, _m):
        self.assertEqual(feriados.sumar_dias_habiles("CL", date(2026, 12, 23), 3), date(2026, 12, 28))
