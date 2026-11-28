"""Carga la semilla del modelo de datos. Idempotente: corre en cada arranque del contenedor (entrypoint.sh).

1. Ejecuta db/herramientas/cargar_csv.py <SEMILLA_PATH> (Hito 7 de db/PLAN.md) con DATABASE_URL.
2. Crea el acceso (auth_user de Django) de cada usuario de usuario.csv que aún no lo tenga:
   username = id del usuario, email = <primer nombre>@demo.mandale.app, contraseña = DEMO_PASSWORD.
   Sin DEMO_PASSWORD el acceso se crea sin contraseña (no se puede iniciar sesión).
"""
import csv
import os
import subprocess
import sys
import unicodedata
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

DOMINIO_DEMO = "demo.mandale.app"


def cargador() -> Path | None:
    for base in (Path(settings.BASE_DIR) / "db", Path(settings.BASE_DIR).parent / "db"):
        f = base / "herramientas" / "cargar_csv.py"
        if f.exists():
            return f
    return None


def email_demo(nombre: str) -> str:
    primero = unicodedata.normalize("NFD", nombre.split()[0]).encode("ascii", "ignore").decode().lower()
    return f"{primero}@{DOMINIO_DEMO}"


class Command(BaseCommand):
    help = "Carga los CSV de SEMILLA_PATH en el esquema mandale y crea los accesos de demo."

    def handle(self, *args, **options):
        carpeta = settings.SEMILLA_PATH
        if not carpeta or not Path(carpeta).is_dir():
            self.stdout.write(f"SEMILLA_PATH no disponible ({carpeta}); se omite la semilla.")
            return
        script = cargador()
        if script is None:
            raise CommandError("No se encontró db/herramientas/cargar_csv.py.")
        resultado = subprocess.run([sys.executable, str(script), str(carpeta)])
        if resultado.returncode != 0:
            raise CommandError("cargar_csv.py falló; revisa el mensaje anterior.")
        self._accesos(Path(carpeta) / "usuario.csv")

    def _accesos(self, archivo: Path):
        if not archivo.exists():
            return
        password = os.environ.get("DEMO_PASSWORD") or None
        User = get_user_model()
        with archivo.open(encoding="utf-8", newline="") as f:
            filas = list(csv.DictReader(f))
        nuevos = 0
        for fila in filas:
            if User.objects.filter(username=fila["id"]).exists():
                continue
            email = email_demo(fila["nombre"])
            if User.objects.filter(email__iexact=email).exists():
                email = f"{fila['id'][:8]}@{DOMINIO_DEMO}"
            User.objects.create_user(username=fila["id"], email=email, password=password)
            nuevos += 1
            self.stdout.write(f"Acceso de demo: {email}")
        self.stdout.write(self.style.SUCCESS(f"Accesos nuevos: {nuevos}."))
