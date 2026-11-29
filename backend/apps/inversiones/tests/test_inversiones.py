"""Fondos por HTTP con la semilla (docs/contratos_api.md §14). El reloj se mueve a mano; sin red (valor cuota del modelo)."""
from datetime import date, datetime
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.db.models import Sum
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.cuentas.management.commands.cargar_semilla import Command
from apps.cuentas.models import Cuenta, Usuario
from apps.inversiones import servicios, valores
from apps.inversiones.models import Fondo, OrdenFondo, PosicionFondo, ValorCuota
from apps.operaciones.models import Asiento, Operacion

BA = ZoneInfo("America/Argentina/Buenos_Aires")


def a_las(dia: date, hora: int, minuto: int = 0) -> datetime:
    return datetime(dia.year, dia.month, dia.day, hora, minuto, tzinfo=BA)


LUNES, MARTES, MIERCOLES = date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 2)


@override_settings(INTEGRACIONES_OFFLINE=True, GEMINI_API_KEY=None, TELEGRAM_TOKEN=None,
                   SERVICE_KEY="clave-servicio", DEMO_PASSWORD="Clave-de-prueba-123")
class InversionesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        Command()._accesos(Path(settings.SEMILLA_PATH) / "usuario.csv")

    def setUp(self):
        cache.clear()
        reloj = patch("django.utils.timezone.now", return_value=a_las(LUNES, 10))
        self.reloj = reloj.start()
        self.addCleanup(reloj.stop)
        self.usuario = Usuario.objects.get(email="valeria@demo.mandale.test")
        self.cliente = APIClient()
        self.cliente.force_authenticate(self.usuario.auth_user)

    def ir(self, dia: date, hora: int, publicar=True):
        self.reloj.return_value = a_las(dia, hora)
        if publicar:
            valores.publicar_hasta()

    def pedir(self, metodo, ruta, datos=None, status=200):
        r = getattr(self.cliente, metodo)("/api/" + ruta, datos or {}, format="json")
        self.assertEqual(r.status_code, status, r.content)
        return r.json()

    def orden(self, datos, status=201):
        return self.pedir("post", "inversiones/ordenes", datos, status)

    def usd(self) -> D:
        return Cuenta.objects.get(usuario=self.usuario, moneda_id="USD", tipo="principal").saldo

    def assertLibroCuadra(self):
        for c in Cuenta.objects.filter(usuario=self.usuario):
            self.assertEqual(c.saldo, Asiento.objects.filter(cuenta=c).aggregate(s=Sum("monto"))["s"] or 0)

    # ---------- catálogo y serie ----------
    def test_catalogo_con_rendimiento_real_y_perfil(self):
        r = self.pedir("get", "fondos")
        self.assertEqual(r["perfil_inversor"], "moderado")
        fondos = {f["codigo"]: f for f in r["fondos"]}
        self.assertEqual([f["codigo"] for f in r["fondos"]], ["liquidez_usd", "renta_fija_usd", "acciones_ar_usd"])
        self.assertEqual({k: f["compatible_con_perfil"] for k, f in fondos.items()},
                         {"liquidez_usd": True, "renta_fija_usd": True, "acciones_ar_usd": False})
        self.assertEqual(fondos["liquidez_usd"]["fecha"], "2026-11-27")  # el viernes; el lunes todavía no cerró
        self.assertAlmostEqual(fondos["liquidez_usd"]["rendimiento_1a"], 0.0098, delta=0.002)
        self.assertAlmostEqual(fondos["acciones_ar_usd"]["rendimiento_1a"], -0.29, delta=0.02)
        self.assertEqual((fondos["renta_fija_usd"]["dias_liquidacion"], fondos["renta_fija_usd"]["hora_corte"]), (1, "15:00"))
        serie = self.pedir("get", "fondos/acciones_ar_usd/serie")["serie"]
        self.assertGreaterEqual(len(serie), 250)
        corta = self.pedir("get", "fondos/acciones_ar_usd/serie?desde=2026-11-01")["serie"]
        self.assertEqual(corta[0]["fecha"], "2026-11-02")
        self.pedir("get", "fondos/no_existe/serie", status=404)

    # ---------- calendario ----------
    def test_horario_de_corte_y_dias_habiles(self):
        rf, acciones = Fondo.objects.get(codigo="renta_fija_usd"), Fondo.objects.get(codigo="acciones_ar_usd")
        self.assertEqual(servicios.fechas(rf, a_las(LUNES, 14, 59)), (LUNES, MARTES))
        self.assertEqual(servicios.fechas(rf, a_las(LUNES, 15)), (MARTES, MIERCOLES))
        viernes = date(2026, 12, 4)
        self.assertEqual(servicios.fechas(acciones, a_las(viernes, 16)), (date(2026, 12, 7), date(2026, 12, 9)))
        self.assertEqual(servicios.fechas(rf, a_las(date(2026, 12, 5), 10)), (date(2026, 12, 7), date(2026, 12, 8)))
        # Feriado (8 de diciembre en AR): se salta
        feriado = date(2026, 12, 8)
        with patch("apps.inversiones.valores.es_habil", lambda pais, d: d.weekday() < 5 and d != feriado):
            self.assertEqual(servicios.fechas(rf, a_las(date(2026, 12, 7), 16)), (date(2026, 12, 9), date(2026, 12, 10)))
            self.assertEqual(servicios.fechas(acciones, a_las(date(2026, 12, 7), 10)),
                             (date(2026, 12, 7), date(2026, 12, 10)))

    def test_publicacion_al_cierre_y_determinista(self):
        self.assertEqual(valores.publicar_hasta(), 0)  # lunes 10:00: el lunes no cerró
        self.ir(LUNES, 19, publicar=False)
        self.assertEqual(valores.publicar_hasta(), 3)
        self.assertEqual(valores.publicar_hasta(), 0)  # idempotente
        v = ValorCuota.objects.get(fondo_id="liquidez_usd", fecha=LUNES)
        self.assertEqual(v.fuente, "modelo")
        esperado = ValorCuota.objects.get(fondo_id="liquidez_usd", fecha=date(2026, 11, 27)).valor * D(
            str(1 + valores.variacion_modelo("liquidez_usd", "liquidez_usd", LUNES)))
        self.assertEqual(v.valor, esperado.quantize(D("0.000001")))
        self.ir(date(2026, 12, 6), 20, publicar=False)  # domingo: publica martes a viernes, nunca el fin de semana
        self.assertEqual(valores.publicar_hasta(), 12)
        self.assertFalse(ValorCuota.objects.filter(fecha__in=[date(2026, 12, 5), date(2026, 12, 6)]).exists())

    # ---------- suscripción y rescate ----------
    def test_suscribir_concertar_liquidar_y_rescatar_con_comision(self):
        inicial = self.usd()
        datos = {"fondo": "renta_fija_usd", "tipo": "suscripcion", "monto": 500, "clave_idempotencia": "s1"}
        sim = self.pedir("post", "inversiones/simular", datos)
        self.assertEqual((sim["fecha_concertacion"], sim["fecha_liquidacion"], sim["comision"]),
                         ("2026-11-30", "2026-12-01", 0))
        self.assertFalse(OrdenFondo.objects.exists())

        o = self.orden(datos)
        self.assertEqual((o["estado"], o["fecha_concertacion"], o["fecha_liquidacion"]), ("pendiente", "2026-11-30", "2026-12-01"))
        self.assertIsNone(o["valor_cuota"])  # el precio no se conoce al pedir
        self.assertEqual(self.orden(datos)["orden_id"], o["orden_id"])
        self.assertEqual(self.orden({**datos, "monto": 400}, 409)["error"], "clave_repetida_otros_datos")
        self.assertEqual(self.usd(), inicial - 500)  # el efectivo sale al pedir

        self.ir(LUNES, 19)
        mias = self.pedir("get", "me/inversiones")
        orden = mias["ordenes_pendientes"][0]
        vc = ValorCuota.objects.get(fondo_id="renta_fija_usd", fecha=LUNES).valor
        self.assertEqual((orden["estado"], orden["valor_cuota"]), ("concertada", float(vc)))
        self.assertEqual(D(str(orden["cuotapartes"])), (D("500") / vc).quantize(D("0.000001"), rounding="ROUND_DOWN"))
        self.assertEqual(mias["posiciones"], [])  # T+1: todavía no se liquidó

        self.ir(MARTES, 10)
        mias = self.pedir("get", "me/inversiones")
        self.assertEqual(mias["ordenes_pendientes"], [])
        pos = mias["posiciones"][0]
        self.assertEqual((pos["fondo"], pos["costo"], pos["cuotapartes"]), ("renta_fija_usd", 500, orden["cuotapartes"]))
        self.assertEqual(pos["valorizacion"], round(orden["cuotapartes"] * float(vc), 2))

        # Rescate total al día siguiente: menos de 30 días → 0,5 % de comisión
        r = self.orden({"fondo": "renta_fija_usd", "tipo": "rescate", "total": True, "clave_idempotencia": "r1"})
        self.assertEqual((r["estado"], r["fecha_concertacion"], r["fecha_liquidacion"]), ("pendiente", "2026-12-01", "2026-12-02"))
        self.assertEqual(self.orden({"fondo": "renta_fija_usd", "tipo": "rescate", "cuotapartes": 1,
                                     "clave_idempotencia": "r2"}, 409)["error"], "posicion_insuficiente")
        self.ir(MARTES, 19)
        mias = self.pedir("get", "me/inversiones")
        rescate = mias["ordenes_pendientes"][0]
        vc2 = ValorCuota.objects.get(fondo_id="renta_fija_usd", fecha=MARTES).valor
        bruto = round(orden["cuotapartes"] * float(vc2), 2)
        self.assertEqual((rescate["estado"], rescate["monto"], rescate["comision"]),
                         ("concertada", bruto, round(bruto * 0.005, 2)))
        self.assertEqual(mias["posiciones"], [])
        self.assertEqual(mias["por_liquidar_usd"], round(bruto - rescate["comision"], 2))

        self.ir(MIERCOLES, 9)
        self.pedir("get", "me/inversiones")
        self.assertEqual(self.usd(), inicial - 500 + D(str(bruto)) - D(str(rescate["comision"])))
        tipos = Operacion.objects.filter(usuario=self.usuario, categoria_id="inversiones").values_list("tipo", flat=True)
        self.assertEqual(sorted(tipos), ["rescate", "suscripcion"])
        self.assertLibroCuadra()

    def test_liquidez_t0_sin_comision(self):
        self.orden({"fondo": "liquidez_usd", "tipo": "suscripcion", "monto": 100, "clave_idempotencia": "l1"})
        self.ir(LUNES, 19)
        pos = self.pedir("get", "me/inversiones")["posiciones"][0]  # concertada y liquidada el mismo día
        self.assertEqual(pos["fondo"], "liquidez_usd")
        self.ir(MARTES, 10)
        r = self.orden({"fondo": "liquidez_usd", "tipo": "rescate", "monto": 50, "clave_idempotencia": "l2"})
        self.assertEqual(r["fecha_liquidacion"], "2026-12-01")
        self.ir(MARTES, 19)
        mias = self.pedir("get", "me/inversiones")
        self.assertEqual(mias["ordenes_pendientes"], [])
        orden = OrdenFondo.objects.get(clave_idempotencia="l2")
        self.assertEqual((orden.estado, orden.comision), ("liquidada", 0))
        self.assertAlmostEqual(float(orden.monto), 50, delta=0.05)

    def test_precio_desconocido_hasta_el_cierre(self):
        self.orden({"fondo": "liquidez_usd", "tipo": "suscripcion", "monto": 100, "clave_idempotencia": "p"})
        # Aunque alguien cargue el valor del día antes de tiempo, no se usa hasta el cierre
        with connection.cursor() as cur:
            cur.execute("INSERT INTO mandale.valor_cuota VALUES ('liquidez_usd', %s, 1.5, 'modelo')", [LUNES])
        self.assertEqual(self.pedir("get", "me/inversiones")["ordenes_pendientes"][0]["estado"], "pendiente")
        self.assertEqual(self.pedir("get", "fondos")["fondos"][0]["fecha"], "2026-11-27")

    # ---------- reglas y errores ----------
    def test_perfil_minimo_y_errores(self):
        acciones = {"fondo": "acciones_ar_usd", "tipo": "suscripcion", "monto": 100, "clave_idempotencia": "a"}
        self.assertEqual(self.orden(acciones, 409)["error"], "perfil_no_compatible")
        self.assertEqual(self.orden({**acciones, "acepta_riesgo": True})["estado"], "pendiente")
        self.assertEqual(self.orden({"fondo": "renta_fija_usd", "tipo": "suscripcion", "monto": 5,
                                     "clave_idempotencia": "b"}, 400)["error"], "bajo_minimo")
        self.assertEqual(self.orden({"fondo": "liquidez_usd", "tipo": "suscripcion", "monto": 999999,
                                     "clave_idempotencia": "c"}, 409)["error"], "saldo_insuficiente")
        self.assertEqual(self.orden({"fondo": "liquidez_usd", "tipo": "rescate", "cuotapartes": 10,
                                     "clave_idempotencia": "d"}, 409)["error"], "posicion_insuficiente")
        self.assertEqual(self.orden({"fondo": "liquidez_usd", "tipo": "rescate", "cuotapartes": 10, "total": True,
                                     "clave_idempotencia": "e"}, 400)["error"], "datos_invalidos")
        self.assertFalse(PosicionFondo.objects.filter(usuario=self.usuario).exists())
        self.assertLibroCuadra()

    def test_bot_solo_consulta(self):
        bot = APIClient()
        bot.credentials(HTTP_X_SERVICE_KEY="clave-servicio")
        self.assertEqual(bot.get("/api/fondos").json()["error"], "no_vinculado")
        datos = {"fondo": "liquidez_usd", "tipo": "suscripcion", "monto": 10, "clave_idempotencia": "x"}
        self.assertEqual(bot.post("/api/inversiones/ordenes", datos, format="json").status_code, 403)
        self.assertEqual(bot.post("/api/inversiones/simular", datos, format="json").status_code, 403)
        self.assertEqual(APIClient().get("/api/me/inversiones").status_code, 401)
