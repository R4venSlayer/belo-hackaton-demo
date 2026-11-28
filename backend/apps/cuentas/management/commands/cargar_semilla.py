"""Carga el set mínimo de datos desde SEMILLA_PATH. Idempotente: se puede correr en cada arranque.

- usuarios.csv: nombre, telegram_chat_id, email, alias, pais, saldo_usd
  Si DEMO_PASSWORD está definido, los usuarios con email pueden iniciar sesión con esa contraseña.
- registro_titulares.csv: pais, clave, titular, institucion, usuario_alias
- Estado inicial "ok" para todas las redes.
"""
import csv
import os
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.cuentas.models import Usuario
from apps.envios.dominio.paises import PAISES
from apps.envios.dominio.validadores import validar_clave
from apps.gestion import libro
from apps.proveedor.models import EstadoRed, RegistroTitular


class Command(BaseCommand):
    help = "Carga los CSV de la semilla sin duplicar datos."

    def handle(self, *args, **options):
        for codigo in PAISES:
            EstadoRed.objects.get_or_create(pais=codigo)

        if not settings.SEMILLA_PATH:
            self.stdout.write("SEMILLA_PATH no definido; se omite la semilla.")
            return
        carpeta = Path(settings.SEMILLA_PATH)
        if not carpeta.is_dir():
            self.stdout.write(f"No existe {carpeta}; se omite la semilla.")
            return

        with transaction.atomic():
            nu = self._usuarios(carpeta / "usuarios.csv")
            nt = self._titulares(carpeta / "registro_titulares.csv")
        self.stdout.write(self.style.SUCCESS(f"Semilla: {nu} usuarios nuevos, {nt} titulares nuevos."))

    @staticmethod
    def _filas(archivo: Path) -> list[dict]:
        if not archivo.exists():
            return []
        with archivo.open(encoding="utf-8", newline="") as f:
            return [{k: (v or "").strip() for k, v in fila.items()} for fila in csv.DictReader(f)]

    def _usuarios(self, archivo: Path) -> int:
        password = os.environ.get("DEMO_PASSWORD")
        User = get_user_model()
        nuevos = 0
        for fila in self._filas(archivo):
            alias = fila.get("alias") or None
            email = (fila.get("email") or "").lower() or None
            existente = Usuario.objects.filter(alias=alias).first() if alias else Usuario.objects.filter(nombre=fila["nombre"], alias=None).first()
            if existente:
                continue
            user = None
            if email and not User.objects.filter(username=email).exists():
                user = User.objects.create_user(username=email, email=email, password=password)  # sin contraseña: no puede ingresar
            perfil = Usuario.objects.create(
                nombre=fila["nombre"], alias=alias, pais=fila.get("pais") or "AR", user=user,
                telegram_chat_id=int(fila["telegram_chat_id"]) if fila.get("telegram_chat_id") else None,
            )
            saldo = Decimal(fila.get("saldo_usd") or "0")
            if saldo > 0:
                libro.mover(perfil.cuenta("USD"), saldo, "ajuste", descripcion="Saldo inicial (semilla)")
            nuevos += 1
        return nuevos

    def _titulares(self, archivo: Path) -> int:
        nuevos = 0
        for fila in self._filas(archivo):
            v = validar_clave(fila["pais"], fila["clave"])
            if not v.valida:
                self.stderr.write(f"Clave inválida en la semilla, se omite: {fila['pais']} {fila['clave']} ({v.motivo})")
                continue
            usuario = Usuario.objects.filter(alias=fila.get("usuario_alias")).first() if fila.get("usuario_alias") else None
            _, creado = RegistroTitular.objects.get_or_create(
                pais=fila["pais"], clave=v.normalizada,
                defaults={"titular": fila["titular"], "institucion": fila["institucion"], "usuario_interno": usuario},
            )
            nuevos += creado
        return nuevos
