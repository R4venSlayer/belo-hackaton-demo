import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Desarrollo local sin Docker: lee backend/.env si existe. En Docker las variables vienen de infra/.env.
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost").split(",")
CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o]

# Detrás de Caddy (HTTPS termina en el proxy)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework", "rest_framework_simplejwt.token_blacklist", "drf_spectacular",
    "drf_spectacular_sidecar",  # Swagger UI servido localmente (la CSP de Caddy no permite CDN)
    # Modelos del esquema mandale (managed = False), según docs/modelo_datos.md §5
    "apps.referencia", "apps.cuentas", "apps.operaciones", "apps.riesgo", "apps.telegram",
    "apps.credito", "apps.inversiones",
    # Casos de uso y API
    "apps.gestion", "apps.envios", "apps.ia", "apps.proveedor",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",   # justo después de Security
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# Django se conecta como mandale_app (DATABASE_URL). La URL de administrador (DATABASE_ADMIN_URL)
# la usan solo los scripts de arranque de db/herramientas/ (docs/DECISIONES.md S1).
from urllib.parse import unquote, urlsplit  # noqa: E402

_bd = urlsplit(os.environ["DATABASE_URL"])
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _bd.path.lstrip("/"),
        "USER": unquote(_bd.username or ""),
        "PASSWORD": unquote(_bd.password or ""),
        "HOST": _bd.hostname or "db",
        "PORT": str(_bd.port or 5432),
        "CONN_MAX_AGE": 60,
        # Tablas del negocio en "mandale" (scripts de db/), las de Django en "public".
        # public va primero: PostgreSQL crea los objetos en el primer esquema del search_path, y
        # mandale_app no tiene CREATE sobre mandale (migrate fallaría). Los nombres no chocan, así que
        # "operacion", "usuario", etc. se resuelven en mandale. Ver db/PENDIENTES.md.
        "OPTIONS": {"options": "-c search_path=public,mandale"},
        "TEST": {"NAME": "test_mandale"},
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "es"
TIME_ZONE = "UTC"  # docs/modelo_datos.md §5: todas las fechas en UTC
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

APPEND_SLASH = False   # rutas sin barra final

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "apps.cuentas.errores.manejador",  # formato {"error", "mensaje"}
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.telegram.autenticacion.AutenticacionJWT",     # PWA: Bearer (401 token_expirado si venció)
        "apps.telegram.autenticacion.ClaveServicio",        # bot: X-Service-Key + X-Chat-Id
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_THROTTLE_RATES": {"auth": "5/min", "ia": "30/min"},  # ScopedRateThrottle
    # Caddy es el único proxy: la IP real es la última de X-Forwarded-For (A3). Sin esto DRF usa el encabezado
    # completo y un cliente que antepone IP inventadas evade el límite. Ver backend/PENDIENTES.md (túnel).
    "NUM_PROXIES": 1,
    "COERCE_DECIMAL_TO_STRING": False,
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Mándale API",
    "VERSION": "0.1.0",
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
    "REDOC_DIST": "SIDECAR",
}

# Caché en archivos y no en memoria: Gunicorn corre 2 workers y todos deben ver los mismos límites de uso
# (5 intentos de inicio de sesión por minuto) y las tasas en caché.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.filebased.FileBasedCache",
        "LOCATION": os.environ.get("CACHE_DIR", str(Path(tempfile.gettempdir()) / "mandale-cache")),
    }
}

# Autenticación OAuth2 con JWT (docs/contratos_api.md, sección 2)
from datetime import timedelta  # noqa: E402

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "ALGORITHM": "HS256",
    "USER_ID_CLAIM": "sub",
    "SIGNING_KEY": os.environ["JWT_SIGNING_KEY"],          # distinta de DJANGO_SECRET_KEY
    "AUTH_HEADER_TYPES": ("Bearer",),
}
REFRESH_COOKIE = {"key": "__Host-mandale_refresh", "httponly": True, "secure": True,
                  "samesite": "Strict", "path": "/", "max_age": 7 * 24 * 3600}
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
SESSION_COOKIE_SECURE = True   # en http://localhost los navegadores aceptan cookies Secure
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD")

MODELO_PATH = os.environ.get("MODELO_PATH")
SEMILLA_PATH = os.environ.get("SEMILLA_PATH")
SERVICE_KEY = os.environ.get("SERVICE_KEY")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
# Se prueban en orden si el principal está retirado (404), sin cuota (429) o saturado (500/503).
GEMINI_MODELOS_RESPALDO = os.environ.get("GEMINI_MODELOS_RESPALDO", "gemini-3.8-flash,gemini-3.1-flash-lite")
GEMINI_TIMEOUT = float(os.environ.get("GEMINI_TIMEOUT", "20"))

# Pausa de seguridad de los envíos de riesgo alto (operacion.disponible_desde)
PAUSA_RIESGO_ALTO_SEGUNDOS = int(os.environ.get("PAUSA_RIESGO_ALTO_SEGUNDOS", "900"))
# Estado de las redes del proveedor sandbox, p. ej. "CO:degradado,BR:caido" (vacío = todas funcionando)
REDES_ESTADO = os.environ.get("REDES_ESTADO", "")

# Las pruebas crean el esquema mandale en la base de prueba con db/herramientas/crear_bd.py
TEST_RUNNER = "config.test_runner.RunnerConEsquemaMandale"

# Servicios externos (fase 2): tiempo máximo por llamada y vigencia de la caché.
INTEGRACIONES_TIMEOUT = float(os.environ.get("INTEGRACIONES_TIMEOUT", "6"))
INTEGRACIONES_OFFLINE = os.environ.get("INTEGRACIONES_OFFLINE", "false").lower() == "true"
# Reloj de la demo (apps/operaciones/reloj.py): fecha y hora ISO con zona, o vacío para el reloj real
RELOJ_DEMO = os.environ.get("RELOJ_DEMO") or None
# false (por defecto): cotizar con la tasa de la base (cifras de la demo fijas). true: tasa en vivo, sin guardarla (A1)
TASAS_EN_VIVO = os.environ.get("TASAS_EN_VIVO", "false").lower() == "true"
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
BOT_USERNAME = os.environ.get("BOT_USERNAME", "MandaleBot")

# Logs a stdout (Docker los recoge). No registrar mensajes, montos ni tokens.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
    # httpx registra URLs completas en INFO (pueden incluir claves consultadas): solo advertencias.
    "loggers": {
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
    },
}
