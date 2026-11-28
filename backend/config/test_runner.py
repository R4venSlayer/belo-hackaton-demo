"""Runner de pruebas: Django crea la base de prueba y aquí se le aplica el esquema mandale y la semilla.

Las tablas del negocio no las crea migrate (managed = False): las crean los scripts de db/sql/.
La base de prueba la crea el usuario de DATABASES, así que las pruebas corren con un usuario que pueda
crear bases (en Docker: DATABASE_URL="$DATABASE_ADMIN_URL", ver README).
"""
import sys
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.test.runner import DiscoverRunner
from psycopg.conninfo import make_conninfo


def herramientas_db() -> Path:
    for base in (Path(settings.BASE_DIR) / "db", Path(settings.BASE_DIR).parent / "db"):
        if (base / "herramientas" / "crear_bd.py").exists():
            return base / "herramientas"
    raise FileNotFoundError("No se encontró db/herramientas")


def carpeta_semilla() -> Path | None:
    for c in (settings.SEMILLA_PATH, Path(settings.BASE_DIR).parent / "ml" / "data" / "semilla"):
        if c and (Path(c) / "usuario.csv").exists():
            return Path(c)
    return None


class RunnerConEsquemaMandale(DiscoverRunner):
    def setup_databases(self, **kwargs):
        config = super().setup_databases(**kwargs)
        sys.path.insert(0, str(herramientas_db()))
        import cargar_csv
        import crear_bd

        s = connection.settings_dict
        url = make_conninfo(dbname=s["NAME"], user=s["USER"], password=s["PASSWORD"], host=s["HOST"], port=s["PORT"])
        crear_bd.aplicar(url, s["NAME"])
        semilla = carpeta_semilla()
        if semilla:
            cargar_csv.cargar(url, semilla)
        return config
