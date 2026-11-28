import logging
from pathlib import Path

from django.apps import AppConfig
from django.conf import settings

log = logging.getLogger(__name__)


class RiesgoConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.riesgo"
    modelo = None  # se carga una sola vez al arrancar

    def ready(self):
        ruta = settings.MODELO_PATH
        if not ruta or not Path(ruta).exists():
            log.warning("Modelo de riesgo no disponible (MODELO_PATH=%s); solo reglas.", ruta)
            return
        import joblib

        RiesgoConfig.modelo = joblib.load(ruta)
        log.info("Modelo de riesgo cargado desde %s", ruta)
