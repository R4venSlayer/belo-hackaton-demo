"""Carga el set mínimo de datos de demo desde SEMILLA_PATH. Idempotente."""
import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.cuentas.models import Usuario


class Command(BaseCommand):
    help = "Carga los CSV de la semilla (no duplica si ya hay datos)."

    def handle(self, *args, **options):
        if not settings.SEMILLA_PATH:
            self.stdout.write("SEMILLA_PATH no definido; se omite la semilla.")
            return
        carpeta = Path(settings.SEMILLA_PATH)
        if not carpeta.is_dir():
            self.stdout.write(f"No existe {carpeta}; se omite la semilla.")
            return
        if Usuario.objects.exists():
            self.stdout.write("Ya hay datos; la semilla no se vuelve a cargar.")
            return

        with transaction.atomic():
            n = self._usuarios(carpeta / "usuarios.csv")
        self.stdout.write(self.style.SUCCESS(f"Semilla cargada: {n} usuarios."))

    def _usuarios(self, archivo: Path) -> int:
        if not archivo.exists():
            return 0
        with archivo.open(encoding="utf-8", newline="") as f:
            filas = list(csv.DictReader(f))
        Usuario.objects.bulk_create(
            Usuario(
                nombre=fila["nombre"],
                telegram_chat_id=int(fila["telegram_chat_id"]) if fila.get("telegram_chat_id") else None,
            )
            for fila in filas
        )
        return len(filas)
