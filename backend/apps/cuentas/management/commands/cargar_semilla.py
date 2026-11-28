"""Carga los CSV y vincula las identidades de demo de la semilla."""
import csv
import subprocess
import sys
from django.db import transaction
from apps.cuentas.models import Usuario
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

def cargador() -> Path | None:
    for base in (Path(settings.BASE_DIR) / "db", Path(settings.BASE_DIR).parent / "db"):
        f = base / "herramientas" / "cargar_csv.py"
        if f.exists():
            return f
    return None


class Command(BaseCommand):
    help = "Carga los CSV de SEMILLA_PATH en el esquema mandale y crea los accesos de demo."

    def handle(self, *args, **options):
        carpeta = settings.SEMILLA_PATH
        if not carpeta or not Path(carpeta).is_dir():
            self.stdout.write(f"SEMILLA_PATH no disponible ({carpeta}); se omite la semilla.")
            return
        if len(settings.DEMO_PASSWORD or "") < 12:
            raise CommandError("DEMO_PASSWORD debe tener al menos 12 caracteres.")
        script = cargador()
        if script is None:
            raise CommandError("No se encontró db/herramientas/cargar_csv.py.")
        resultado = subprocess.run([sys.executable, str(script), str(carpeta)])
        if resultado.returncode != 0:
            raise CommandError("cargar_csv.py falló; revisa el mensaje anterior.")
        self._accesos(Path(carpeta) / "usuario.csv")

    @transaction.atomic
    def _accesos(self, archivo: Path):
        User = get_user_model()
        with archivo.open(encoding="utf-8", newline="") as csvfile:
            for fila in csv.DictReader(csvfile):
                email = fila["email"].lower()
                if not email.endswith("@demo.mandale.test"):
                    continue
                perfil = Usuario.objects.select_for_update().get(pk=fila["id"], email=email)
                cuenta = User.objects.filter(username=email).first()
                if cuenta is None:
                    # La versión anterior identificaba la cuenta por el UUID del perfil.
                    cuenta = User.objects.filter(username=fila["id"]).first() or User()
                    cuenta.username = cuenta.email = email
                    cuenta.set_password(settings.DEMO_PASSWORD)
                    cuenta.save()
                if perfil.auth_user_id != cuenta.pk:
                    perfil.auth_user_id = cuenta.pk
                    perfil.save(update_fields=["auth_user"])
