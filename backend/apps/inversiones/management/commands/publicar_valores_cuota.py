"""Publica el valor cuota de los días hábiles cerrados que faltan y procesa las órdenes.

    python manage.py publicar_valores_cuota [--hasta AAAA-MM-DD]

Lo usará el cierre diario (fase C5). Es un comando del equipo, no un endpoint (docs/DECISIONES.md D2).
"""
from datetime import date

from django.core.management.base import BaseCommand

from apps.inversiones import servicios, valores


class Command(BaseCommand):
    help = "Publica los valores cuota pendientes y concierta o liquida las órdenes de fondos."

    def add_arguments(self, parser):
        parser.add_argument("--hasta", type=date.fromisoformat, default=None)

    def handle(self, *args, hasta=None, **opciones):
        publicados = valores.publicar_hasta(hasta)
        procesadas = servicios.procesar()
        self.stdout.write(f"valores cuota publicados: {publicados} · órdenes procesadas: {procesadas}")
