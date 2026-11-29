"""Cierre diario (fase C5) con la semilla: débito automático, mora, ofertas, fondos, recordatorios y reloj de la demo."""
from datetime import date, datetime, timedelta, timezone as tz
from decimal import Decimal as D
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command
from django.db.models import Sum
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from apps.credito.models import Credito, Cuota, OfertaCredito
from apps.credito import servicios
from apps.cuentas.management.commands.cargar_semilla import Command
from apps.cuentas.models import Cuenta, Usuario
from apps.inversiones import servicios as fondos
from apps.inversiones.models import Fondo, OrdenFondo, ValorCuota
from apps.operaciones import reloj
from apps.operaciones.models import Asiento, Operacion
from apps.telegram.models import Notificacion, VinculoTelegram

BA = ZoneInfo("America/Argentina/Buenos_Aires")


def cerrar(*fechas: str) -> str:
    salida = StringIO()
    if len(fechas) == 1:
        call_command("cerrar_dia", "--fecha", fechas[0], stdout=salida)
    else:
        call_command("cerrar_dia", "--fecha", fechas[0], "--hasta", fechas[1], stdout=salida)
    return salida.getvalue()


@override_settings(INTEGRACIONES_OFFLINE=True, TELEGRAM_TOKEN=None, DEMO_PASSWORD="Clave-de-prueba-123")
class CierreTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        Command()._accesos(Path(settings.SEMILLA_PATH) / "usuario.csv")

    def setUp(self):
        cache.clear()
        self.martin = Usuario.objects.get(email="martin@demo.mandale.test")
        self.credito = Credito.objects.get(usuario=self.martin)

    def cuotas(self):
        return {c.numero: c for c in Cuota.objects.filter(credito=self.credito)}

    def assertLibroCuadra(self, usuario):
        for c in Cuenta.objects.filter(usuario=usuario):
            self.assertEqual(c.saldo, Asiento.objects.filter(cuenta=c).aggregate(s=Sum("monto"))["s"] or 0)

    def test_mora_y_punitorio_devengado(self):
        cerrar("2026-11-28")
        c = self.cuotas()
        self.assertEqual([c[n].estado for n in range(1, 7)],
                         ["pagada", "pagada", "vencida", "pendiente", "pendiente", "pendiente"])
        # 10 días de atraso: capital × 22 % × 0,05 / 365 × 10
        esperado = (c[3].capital * D("0.22") * D("0.05") / 365 * 10).quantize(D("0.01"))
        self.assertEqual(c[3].punitorio, esperado)
        cerrar("2026-12-19")  # la cuota 4 venció el 18: ahora son dos
        c = self.cuotas()
        self.assertEqual((c[3].estado, c[4].estado), ("vencida", "vencida"))
        self.assertGreater(c[3].punitorio, esperado)
        self.assertEqual(Credito.objects.get(pk=self.credito.pk).estado, "en_mora")

    def test_debito_automatico_paga_lo_vencido_en_orden(self):
        Credito.objects.filter(pk=self.credito.pk).update(debito_automatico=True)
        salida = cerrar("2026-12-18")  # vence la 4 y la 3 sigue impaga
        self.assertIn("debitos 2", salida)
        c = self.cuotas()
        self.assertEqual((c[3].estado, c[4].estado, c[5].estado), ("pagada", "pagada", "pendiente"))
        self.assertGreater(c[3].punitorio, 0)  # la 3 pagó su punitorio
        self.assertEqual(Credito.objects.get(pk=self.credito.pk).estado, "vigente")
        # Idempotente: el mismo cierre no vuelve a debitar
        pagos = Operacion.objects.filter(usuario=self.martin, tipo="pago_credito").count()
        cerrar("2026-12-18")
        self.assertEqual(Operacion.objects.filter(usuario=self.martin, tipo="pago_credito").count(), pagos)
        self.assertLibroCuadra(self.martin)

    def test_debito_sin_saldo_no_paga_y_queda_en_mora(self):
        Credito.objects.filter(pk=self.credito.pk).update(debito_automatico=True)
        cop = Cuenta.objects.get(usuario=self.martin, moneda_id="COP")
        with patch("apps.credito.servicios._registrar_pago",
                   side_effect=servicios.SaldoInsuficiente()):
            salida = cerrar("2026-12-18")
        self.assertIn("debitos_sin_saldo 1", salida)
        self.assertEqual(Cuenta.objects.get(pk=cop.pk).saldo, cop.saldo)
        self.assertEqual(Credito.objects.get(pk=self.credito.pk).estado, "en_mora")

    def test_recordatorio_un_dia_antes_y_una_sola_vez(self):
        VinculoTelegram.objects.create(usuario=self.martin, chat_id=99)
        self.assertIn("recordatorios 1", cerrar("2026-12-17"))
        self.assertIn("recordatorios 0", cerrar("2026-12-17"))
        n = Notificacion.objects.get(tipo="cuota_por_vencer")
        self.assertEqual((n.payload["cuota"], n.payload["vencimiento"]), (4, "2026-12-18"))

    def test_ofertas_vencidas(self):
        valeria = Usuario.objects.get(email="valeria@demo.mandale.test")
        with patch("django.utils.timezone.now", return_value=datetime(2026, 11, 28, 15, tzinfo=tz.utc)):
            servicios.crear_oferta(valeria, D("500"), 6, "oferta-cierre")
        cerrar("2026-11-29")
        self.assertEqual(OfertaCredito.objects.get(clave_idempotencia="oferta-cierre").estado, "ofrecida")
        cerrar("2026-12-01")
        self.assertEqual(OfertaCredito.objects.get(clave_idempotencia="oferta-cierre").estado, "vencida")

    def test_fondos_se_conciertan_y_liquidan_en_el_rango(self):
        valeria = Usuario.objects.get(email="valeria@demo.mandale.test")
        inicial = Cuenta.objects.get(usuario=valeria, moneda_id="USD", tipo="principal").saldo
        viernes_tarde = datetime(2026, 11, 27, 16, tzinfo=BA)  # después del corte: se concierta el lunes 30
        with patch("django.utils.timezone.now", return_value=viernes_tarde):
            o = fondos.crear_orden(valeria, Fondo.objects.get(codigo="renta_fija_usd"), "suscripcion", "s1",
                                   monto=D("300"))
        self.assertEqual(o["fecha_concertacion"], "2026-11-30")
        salida = cerrar("2026-11-28", "2026-12-01")  # sábado a martes: 4 cierres
        self.assertEqual(salida.count("fecha "), 4)
        self.assertTrue(ValorCuota.objects.filter(fondo_id="renta_fija_usd", fecha=date(2026, 12, 1)).exists())
        self.assertFalse(ValorCuota.objects.filter(fecha__in=[date(2026, 11, 28), date(2026, 11, 29)]).exists())
        orden = OrdenFondo.objects.get(clave_idempotencia="s1")
        vc = ValorCuota.objects.get(fondo_id="renta_fija_usd", fecha=date(2026, 11, 30)).valor
        self.assertEqual((orden.estado, orden.valor_cuota), ("liquidada", vc))
        self.assertEqual(Cuenta.objects.get(usuario=valeria, moneda_id="USD", tipo="principal").saldo, inicial - 300)

    def test_rango_invalido(self):
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            call_command("cerrar_dia", "--hasta", "2026-12-01", stdout=StringIO())
        with self.assertRaises(CommandError):
            cerrar("2026-12-05", "2026-12-01")


class RelojTest(SimpleTestCase):
    def tearDown(self):
        reloj.desactivar()

    def test_reloj_de_la_demo_corre_desde_la_fecha_pedida(self):
        destino = datetime(2026, 12, 18, 19, tzinfo=BA)
        reloj.activar(destino)
        ahora = timezone.now()
        self.assertLess(abs((ahora - destino).total_seconds()), 5)
        reloj.desactivar()
        self.assertGreater(abs((timezone.now() - destino).total_seconds()), 3600)

    def test_exige_zona_horaria(self):
        with self.assertRaises(ValueError):
            reloj.activar(datetime(2026, 12, 18, 19))
        reloj.desde_texto(None)  # sin RELOJ_DEMO no cambia nada
        self.assertIs(timezone.now, reloj._original)
