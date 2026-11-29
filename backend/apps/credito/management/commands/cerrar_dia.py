"""Cierre diario de crédito e inversiones (docs/PLAN_CREDITO_E_INVERSIONES.md §9).

    python manage.py cerrar_dia                      # hoy, a la hora actual (lo corre el servicio scheduler)
    python manage.py cerrar_dia --fecha 2026-12-18   # ese día, a las 23:00 de Buenos Aires
    python manage.py cerrar_dia --fecha 2026-12-01 --hasta 2026-12-18   # cada día del rango, en orden

Con --fecha el comando simula el cierre de ese día (reloj de la demo). Para que la PWA vea la misma fecha, el
equipo arranca la app con RELOJ_DEMO (ver infra/reloj_demo.sh). Es un comando del equipo, no un endpoint (D2).
"""
from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.credito import cierre
from apps.inversiones.valores import ZONA

CIERRE = time(23, 0)


class Command(BaseCommand):
    help = "Cierre diario: valor cuota, órdenes, débitos automáticos, mora, ofertas vencidas y recordatorios."

    def add_arguments(self, parser):
        parser.add_argument("--fecha", type=date.fromisoformat, default=None)
        parser.add_argument("--hasta", type=date.fromisoformat, default=None)

    def handle(self, *args, fecha=None, hasta=None, **opciones):
        if hasta and not fecha:
            raise CommandError("--hasta necesita --fecha (el primer día del rango).")
        if fecha is None:
            self._mostrar(cierre.cerrar(timezone.now().astimezone(ZONA).date()))
            return
        hasta = hasta or fecha
        if hasta < fecha or (hasta - fecha).days > 400:
            raise CommandError("El rango va de --fecha a --hasta, como mucho 400 días.")
        dia = fecha
        while dia <= hasta:
            momento = datetime.combine(dia, CIERRE, tzinfo=ZONA)
            with patch("django.utils.timezone.now", return_value=momento):
                self._mostrar(cierre.cerrar(dia))
            dia += timedelta(days=1)

    def _mostrar(self, r: dict):
        self.stdout.write(" · ".join(f"{k} {v}" for k, v in r.items()))
