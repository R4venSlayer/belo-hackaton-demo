"""Carga el set mínimo de datos de demo desde SEMILLA_PATH. Idempotente.

Reutiliza db/herramientas/cargar_csv.py (Hito 7 de db/PLAN.md), que carga los CSV
con COPY sobre el esquema "mandale" y no duplica si los id ya existen.
Mientras ese script no exista, el comando no hace nada.
"""
import subprocess
import sys
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

CARGADOR = Path(settings.BASE_DIR) / "db" / "herramientas" / "cargar_csv.py"


class Command(BaseCommand):
    help = "Carga los CSV de la semilla en el esquema mandale (no duplica)."

    def handle(self, *args, **options):
        carpeta = settings.SEMILLA_PATH
        if not carpeta or not Path(carpeta).is_dir():
            self.stdout.write(f"SEMILLA_PATH no disponible ({carpeta}); se omite la semilla.")
            return
        if not CARGADOR.exists():
            self.stdout.write("db/herramientas/cargar_csv.py aún no existe; se omite la semilla.")
            return

        resultado = subprocess.run([sys.executable, str(CARGADOR), carpeta])
        if resultado.returncode != 0:
            raise CommandError("cargar_csv.py falló; revisa el mensaje anterior.")
        self.stdout.write(self.style.SUCCESS("Semilla cargada."))
