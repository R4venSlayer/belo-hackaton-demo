from django.apps import AppConfig
from django.conf import settings


class OperacionesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.operaciones"

    def ready(self):
        # Reloj de la demo (apps/operaciones/reloj.py): solo si el equipo define RELOJ_DEMO
        from . import reloj

        reloj.desde_texto(settings.RELOJ_DEMO)
