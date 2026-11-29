"""Matemática del crédito con casos calculados a mano (docs/PLAN_CREDITO_E_INVERSIONES.md §5.4)."""
from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.credito.calculo import (condiciones, cronograma_frances, cuota_base, punitorio, sumar_meses,
                                  tasa_anual_efectiva, tir_anual)


class CalculoTest(SimpleTestCase):
    def test_cuota_francesa(self):
        # 1000 al 12 % TNA a 12 meses: 1000 · 0,01 / (1 − 1,01^−12) = 88,8488
        self.assertEqual(cuota_base(D("1000"), D("0.12"), 12), D("88.85"))

    def test_cronograma_cierra_en_cero_y_desglosa(self):
        filas = cronograma_frances(D("1000"), D("0.12"), 12, D("0.001"), D("0.21"), date(2026, 1, 31))
        self.assertEqual(sum(f["capital"] for f in filas), D("1000"))
        primera = filas[0]
        self.assertEqual((primera["interes"], primera["iva"], primera["seguro"]), (D("10.00"), D("2.10"), D("1.00")))
        self.assertEqual(primera["capital"], D("78.85"))
        self.assertEqual(primera["total"], D("91.95"))
        self.assertEqual(filas[0]["vencimiento"], date(2026, 2, 28))  # día 31 → 28

    def test_tea(self):
        self.assertEqual(tasa_anual_efectiva(D("0.24") / 12), D("0.268242"))  # 1,02^12 − 1

    def test_cft_sin_costos_es_la_tea(self):
        filas = cronograma_frances(D("1000"), D("0.12"), 12, D("0"), D("0"), date(2026, 1, 1))
        self.assertAlmostEqual(float(tir_anual(D("1000"), [f["total"] for f in filas])), 0.126825, places=4)

    def test_credito_de_martin_igual_que_la_semilla(self):
        """Mismas cifras que ml/personas_credito.py y docs/contratos_api.md §15."""
        tarifa = SimpleNamespace(tna=D("0.22"), seguro_mensual=D("0.0010"), comision_otorgamiento=D("0"))
        parametro = SimpleNamespace(iva_interes=D("0"), impuesto_desembolso=D("0.004"))
        c = condiciones(D("700000"), 6, tarifa, parametro, date(2026, 8, 18))
        self.assertEqual(c["cuota"], D("124966.09"))
        self.assertEqual(c["tea"], D("0.243597"))
        self.assertEqual(c["cft"], D("0.276049"))
        self.assertEqual((c["impuestos"], c["monto_neto"]), (D("2800.00"), D("697200.00")))
        pagado = c["cronograma"][0]["capital"] + c["cronograma"][1]["capital"]
        self.assertEqual(D("700000") - pagado, D("475091.55"))
        # Para el tope de usura no cuentan el seguro ni el GMF: queda en la TEA
        self.assertAlmostEqual(float(c["costo_tope"]), 0.243597, places=4)

    def test_otorgamiento_sube_el_costo_para_el_tope(self):
        tarifa = SimpleNamespace(tna=D("0.32"), seguro_mensual=D("0"), comision_otorgamiento=D("0.02"))
        parametro = SimpleNamespace(iva_interes=D("0"), impuesto_desembolso=D("0"))
        c = condiciones(D("1000"), 12, tarifa, parametro, date(2026, 1, 1))
        self.assertGreater(c["costo_tope"], c["tea"])
        self.assertEqual(c["monto_neto"], D("980.00"))

    def test_punitorio_diario(self):
        # 1000 × 36,5 % × 0,5 / 365 × 10 días = 5,00
        self.assertEqual(punitorio(D("1000"), D("0.365"), D("0.5"), 10), D("5.00"))
        self.assertEqual(punitorio(D("1000"), D("0.365"), D("0.5"), 0), D("0"))

    def test_sumar_meses(self):
        self.assertEqual(sumar_meses(date(2026, 11, 15), 2), date(2027, 1, 15))
