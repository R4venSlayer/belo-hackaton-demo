# Mándale: contenedores e imágenes

> Instrucciones puntuales para construir y correr todo el proyecto con Docker,
> en local y en Lightsail. Todos los integrantes deben seguir esta misma base.
> Backend: **Django + Django REST Framework**.

---

## 1. Tecnologías por servicio

| Servicio | Contenedor | Imagen base | Tecnologías |
|---|---|---|---|
| **Backend** (API, riesgo, IA) | `app` | `python:3.12-slim` | Django 5, Django REST Framework, drf-spectacular (OpenAPI y Swagger), Gunicorn, WhiteNoise, ORM de Django + psycopg 3, pandas, NumPy, scikit-learn, XGBoost, joblib, httpx, `google-genai` (Gemini) |
| **Cierre diario** | `scheduler` | La misma imagen que `app` | `python manage.py cerrar_dia` cada hora (idempotente): valor cuota, órdenes de fondos, débitos automáticos, mora, ofertas vencidas y recordatorios |
| **Base de datos** | `db` | `postgres:16-alpine` | PostgreSQL 16 (esquema `mandale` para el negocio, `public` para Django) |
| **Bot de Telegram** | `bot` | `python:3.12-slim` | python-telegram-bot (v21+), httpx, Pydantic v2, python-dotenv |
| **Frontend + HTTPS** | `web` | `node:22-alpine` (compilar) → `caddy:2-alpine` (servir) | React, Vite, vite-plugin-pwa; Caddy 2 como servidor web, proxy al backend y certificados HTTPS automáticos |
| **Entrenamiento** (no es contenedor) | — | Tu computador o Colab | Python 3.12, pandas, scikit-learn, XGBoost, joblib |

**Herramientas necesarias:** Docker Engine y Docker Compose v2 (comando `docker compose`, con espacio).

**Regla de versiones:** las versiones de `xgboost`, `scikit-learn` y `joblib` deben ser **idénticas** en `backend/requirements.txt` y en el entorno donde se entrena el modelo. Si no, el `.joblib` puede no cargar.

---

## 2. Cómo se conectan

```
Internet ──HTTPS──▶ web (Caddy)
                     ├─ /api/*, /admin, /static/*    ──▶ app:8000 (Django + Gunicorn)
                     └─ /*                           ──▶ archivos de la PWA (/srv)

bot ──long polling──▶ Telegram
bot ──HTTP interno──▶ app:8000/api/...

app ──▶ db:5432 (PostgreSQL, volumen "pgdata")
scheduler ──▶ db:5432 (cerrar_dia cada hora; misma imagen y variables que app)
app ──▶ ml/artefactos (solo lectura) (riesgo.joblib)
app ──▶ ml/data/semilla (solo lectura) (set mínimo de datos)
```

- **Un solo dominio:** la PWA y la API comparten origen, así que **no hace falta CORS**.
- **Todas las rutas de la API llevan el prefijo `/api`** (por ejemplo `/api/me/resumen`).
- **Sin barra final en las rutas**, para respetar los contratos: `path("me/resumen", ...)` y, si se usan routers, `DefaultRouter(trailing_slash=False)`.
- **Documentación de contratos:** drf-spectacular genera el OpenAPI en `/api/schema` y Swagger en `/api/docs`. Es la fuente de verdad para frontend y bot.
- **Admin de Django** en `/admin`: útil para revisar datos de la demo. WhiteNoise sirve sus archivos estáticos.
- Solo el contenedor `web` expone puertos (80 y 443). `app`, `scheduler` y `bot` quedan en la red interna de Docker.
- **Reloj de la demo:** `app` y `scheduler` reciben `RELOJ_DEMO` desde el entorno del shell o `infra/.env`. Vacío significa reloj real. Para moverlo: `infra/reloj_demo.sh AAAA-MM-DDTHH:MM:SS-03:00` (y `infra/reloj_demo.sh real` para volver).

---

## 3. Estructura de archivos relevante

```
mandale/
├── backend/
│   ├── manage.py
│   ├── config/              # proyecto Django
│   │   ├── settings.py
│   │   ├── urls.py          # incluye las apps bajo "api/"
│   │   └── wsgi.py
│   ├── apps/
│   │   ├── cuentas/         # usuarios, cuentas por moneda, destinatarios, dispositivos
│   │   ├── gestion/         # resumen, movimientos, por destinatario, rendimiento
│   │   ├── envios/          # cotizar, evaluar, ejecutar, pausar, confirmar
│   │   ├── riesgo/          # perfil, reglas R1–R11, plantillas, carga del .joblib
│   │   ├── ia/              # interpretar pedidos y analizar estafas (Gemini)
│   │   ├── telegram/        # vinculación, clave de servicio, avisos
│   │   └── proveedor/       # capa adaptadora: base.py, simulado.py
│   ├── entrypoint.sh
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .dockerignore
├── bot/
│   ├── bot/                 # paquete del bot (python -m bot)
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .dockerignore
├── frontend/
│   ├── src/ public/ package.json package-lock.json vite.config.ts
│   ├── Dockerfile
│   └── .dockerignore
├── ml/
│   ├── artefactos/riesgo.joblib
│   └── data/semilla/        # CSV del set mínimo
├── infra/
│   ├── docker-compose.yml
│   ├── Caddyfile
│   ├── postgres/init/       # crea mandale_app la primera vez (volumen pgdata vacío)
│   ├── .env.example         # solo DOMINIO (variables del compose, sin secretos)
│   └── env/                 # un archivo por servicio (docs/DECISIONES.md S1)
│       ├── db.env.example   app.env.example   bot.env.example
│       └── *.env            # NO se suben (copiar de los ejemplos)
```

**Convenciones de Django:**
- Cada app tiene `models.py`, `serializers.py` (los contratos), `views.py` y `urls.py`.
- La carga de datos de demo es un comando de administración: `apps/cuentas/management/commands/cargar_semilla.py`, que lee `SEMILLA_PATH` y es **idempotente** (si ya hay datos, no duplica).
- La autenticación del bot es una clase de autenticación de DRF (`apps/telegram/autenticacion.py`, `ClaveServicio`) que valida `X-Service-Key` y resuelve el usuario a partir de `X-Chat-Id`. Las vistas del bot usan `IsAuthenticated` con esa autenticación (no hay clase de permiso aparte, `docs/DECISIONES.md` D10).
- El modelo `riesgo.joblib` se carga **una sola vez** al arrancar (en `RiesgoConfig.ready()` o con una función en caché), no en cada petición.

---

## 4. Dockerfiles

### 4.1 `backend/Dockerfile`

```dockerfile
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DJANGO_SETTINGS_MODULE=config.settings

# XGBoost necesita la librería OpenMP del sistema
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
# El contexto de construcción es la raíz del repositorio (ver docker-compose)
COPY backend/requirements.txt .
RUN pip install -r requirements.txt

COPY backend/ .
COPY db/ ./db/

# Archivos estáticos del admin (los sirve WhiteNoise)
RUN DJANGO_SECRET_KEY=build-only python manage.py collectstatic --noinput

# Usuario sin privilegios y carpeta de datos con permisos correctos
RUN useradd --create-home appuser \
 && chmod +x /app/entrypoint.sh
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/salud')" || exit 1

ENTRYPOINT ["/app/entrypoint.sh"]
# 2 workers con hilos (PostgreSQL admite concurrencia); timeout amplio por las llamadas al LLM
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", \
     "--workers", "2", "--threads", "4", "--timeout", "60", \
     "--access-logfile", "-"]
```

El backend debe tener `GET /api/salud` respondiendo `{"ok": true}`.

### 4.2 `backend/entrypoint.sh`

```sh
#!/bin/sh
set -e
# Esperar a PostgreSQL (DATABASE_URL es la de mandale_app)
until python -c "import psycopg, os; psycopg.connect(os.environ['DATABASE_URL']).close()" 2>/dev/null; do
  echo "Esperando a PostgreSQL..."; sleep 2
done
python manage.py migrate --noinput          # tablas de Django en public (auth_user, lista negra de JWT)
python db/herramientas/crear_bd.py          # esquema mandale (idempotente; DATABASE_ADMIN_URL)
python manage.py cargar_semilla             # datos de demo con cargar_csv.py (idempotente)
unset DATABASE_ADMIN_URL POSTGRES_APP_PASSWORD POSTGRES_LECTURA_PASSWORD   # Gunicorn no las necesita
exec "$@"
```

- `migrate` va antes que `crear_bd.py` porque `mandale.usuario.auth_user_id` referencia `public.auth_user`.
- El usuario `mandale_app` lo crea `infra/postgres/init/01_usuario_app.sh` la primera vez que se crea el volumen; `crear_bd.py` le asigna la contraseña de `POSTGRES_APP_PASSWORD` en cada arranque.
- Detalle: `db/README.md` §1.

### 4.3 `bot/Dockerfile`

```dockerfile
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY bot ./bot

RUN useradd --create-home botuser
USER botuser

CMD ["python", "-m", "bot"]
```

### 4.4 `frontend/Dockerfile` (dos etapas)

```dockerfile
# Etapa 1: compilar la PWA
FROM node:22-alpine AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG VITE_API_URL=/api
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

# Etapa 2: servir con Caddy
FROM caddy:2-alpine
COPY --from=build /web/dist /srv
```

### 4.5 `.dockerignore` (uno por carpeta)

**backend y bot:**
```
__pycache__/
*.pyc
.env
.venv/
*.db
staticfiles/
```

**frontend:**
```
node_modules/
dist/
.env
```

---

## 5. Configuración clave de `backend/config/settings.py`

```python
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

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
    "apps.cuentas", "apps.gestion", "apps.envios", "apps.riesgo",
    "apps.ia", "apps.telegram", "apps.proveedor",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",   # justo después de Security
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]

# DATABASE_URL = mandale_app (docs/DECISIONES.md S1)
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
        "OPTIONS": {"options": "-c search_path=mandale,public"},
    }
}

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

APPEND_SLASH = False   # rutas sin barra final

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "apps.telegram.autenticacion.ClaveServicio",       # bot: X-Service-Key + X-Chat-Id
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_THROTTLE_RATES": {"auth": "5/min"},           # ScopedRateThrottle en /api/auth/token
    "COERCE_DECIMAL_TO_STRING": False,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "apps.cuentas.errores.manejador",  # formato {"error", "mensaje"}
}
# Swagger servido localmente: la CSP de Caddy (script-src 'self') bloquea el CDN y los scripts en línea.
# En config/urls.py se usa SpectacularSwaggerSplitView (el JavaScript va en un archivo aparte).
SPECTACULAR_SETTINGS = {"TITLE": "Mándale API", "VERSION": "0.1.0", "SWAGGER_UI_DIST": "SIDECAR",
                        "SWAGGER_UI_FAVICON_HREF": "SIDECAR", "REDOC_DIST": "SIDECAR"}
# INSTALLED_APPS incluye "drf_spectacular_sidecar".
# config/urls.py: handler404 y handler500 responden JSON bajo /api (docs/DECISIONES.md S2).

# Autenticación OAuth2 con JWT (docs/contratos_api.md, sección 2)
from datetime import timedelta
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": os.environ["JWT_SIGNING_KEY"],          # distinta de DJANGO_SECRET_KEY
    "AUTH_HEADER_TYPES": ("Bearer",),
}
REFRESH_COOKIE = {"key": "__Host-mandale_refresh", "httponly": True, "secure": True,
                  "samesite": "Strict", "path": "/", "max_age": 7 * 24 * 3600}
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD")

MODELO_PATH = os.environ.get("MODELO_PATH")
SEMILLA_PATH = os.environ.get("SEMILLA_PATH")
SERVICE_KEY = os.environ.get("SERVICE_KEY")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
```

**Paquetes mínimos en `backend/requirements.txt`** (fijar versiones exactas con `pip freeze`):
`django`, `djangorestframework`, `djangorestframework-simplejwt`, `argon2-cffi`, `psycopg[binary]`, `drf-spectacular`, `gunicorn`, `whitenoise`, `pandas`, `numpy`, `scikit-learn`, `xgboost`, `joblib`, `httpx`, `google-genai`.

---

## 6. `infra/Caddyfile`

```
{$DOMINIO} {
    encode gzip

    header {
        Strict-Transport-Security "max-age=31536000"
        X-Content-Type-Options "nosniff"
        Referrer-Policy "strict-origin-when-cross-origin"
        Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    }

    @backend path /api/* /admin /admin/* /static/*
    handle @backend {
        reverse_proxy app:8000
    }

    handle {
        root * /srv
        try_files {path} /index.html
        file_server
    }
}
```

- `/api`, `/admin` (con y sin barra) y `/static` van a Django; todo lo demás es la PWA.
- **Encabezados de seguridad:** la CSP (`Content-Security-Policy`) limita qué scripts pueden ejecutarse; es la principal defensa del token de acceso guardado en memoria. Si la PWA necesita otro origen (por ejemplo, otra fuente tipográfica), agregarlo aquí de forma explícita. El admin de Django usa estilos en línea: si se ve mal, ajustar `style-src` solo para `/admin/*`.
- `try_files ... /index.html` permite recargar rutas de la PWA como `/movimientos`.
- Con `DOMINIO=mandale.duckdns.org` (o `3-85-120-45.sslip.io`), Caddy obtiene el certificado HTTPS solo.
- **En local:** `DOMINIO=:80` (HTTP simple en `http://localhost`).

---

## 7. `infra/docker-compose.yml`

```yaml
# Variables: un archivo por servicio en infra/env/ (docs/DECISIONES.md S1). Cada servicio recibe
# solo lo suyo; en el repositorio solo van los ejemplos (infra/env/*.env.example).
# infra/.env (opcional) solo tiene DOMINIO, que usa este archivo para Caddy.
services:
  db:
    image: postgres:16-alpine
    env_file: env/db.env
    environment:
      - TZ=UTC
    command: >
      postgres -c shared_buffers=128MB -c work_mem=4MB
               -c max_connections=30 -c timezone=UTC
    volumes:
      - pgdata:/var/lib/postgresql/data
      # Se ejecuta solo la primera vez (volumen vacío): crea el usuario de la app
      - ./postgres/init:/docker-entrypoint-initdb.d:ro
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U \"$$POSTGRES_USER\" -d \"$$POSTGRES_DB\""]
      interval: 10s
      timeout: 5s
      retries: 5
    restart: unless-stopped
    # Sin "ports": solo accesible dentro de la red de Docker

  app:
    build:
      context: ..
      dockerfile: backend/Dockerfile
    env_file: env/app.env
    depends_on:
      db:
        condition: service_healthy
    volumes:
      - ../ml/artefactos:/app/artefactos:ro
      - ../ml/data/semilla:/app/semilla:ro
    restart: unless-stopped

  bot:
    build:
      context: ../bot
    # Sin acceso a la base ni a las claves del backend
    env_file: env/bot.env
    environment:
      - API_URL=http://app:8000/api
    depends_on:
      app:
        condition: service_healthy
    restart: unless-stopped

  # Pruebas de db/ (no arranca con "up"): docker compose --profile pruebas run --rm pruebas_db
  pruebas_db:
    profiles: ["pruebas"]
    build:
      context: ../db
      dockerfile: Dockerfile.pruebas
    env_file: env/app.env          # usa DATABASE_ADMIN_URL
    environment:
      - SEMILLA_PATH=/semilla
    depends_on:
      db:
        condition: service_healthy
    volumes:
      - ../db:/db:ro
      - ../ml/data/semilla:/semilla:ro
      - ../ml/generar_datos.py:/ml/generar_datos.py:ro   # set completo para el EXPLAIN (Hito 8)

  web:
    build:
      context: ../frontend
    environment:
      - DOMINIO=${DOMINIO:-:80}   # sin secretos; se toma de infra/.env
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile:ro
      - caddy_data:/data
      - caddy_config:/config
    depends_on:
      - app
    restart: unless-stopped

volumes:
  pgdata:
  caddy_data:
  caddy_config:
```

- **`pgdata`:** los datos de PostgreSQL persisten aunque se reconstruyan los contenedores. `docker compose down -v` los borra.
- **`db` no expone puertos:** solo `app` lo alcanza por la red interna. Para consultarlo: `docker compose exec db psql -U mandale_admin -d mandale`.
- **Un `env_file` por servicio** (sección 8): el bot no recibe credenciales de la base ni claves del backend; `web` no recibe secretos.
- **`pruebas_db`** (perfil `pruebas`, no arranca con `up`): corre las pruebas de `db/` con `docker compose --profile pruebas run --rm pruebas_db`. Crea bases temporales y no toca la real.
- **El backend se construye desde la raíz del repositorio** (`context: ..`) para poder copiar también la carpeta `db/` con los scripts SQL. Por eso hace falta un `.dockerignore` **en la raíz** que excluya `frontend/`, `bot/`, `ml/data/`, `**/node_modules`, `**/__pycache__` y `.env`.
- **`caddy_data`:** guarda los certificados. No borrarlo, o Caddy los vuelve a pedir y puede chocar con los límites de Let's Encrypt.
- **El modelo y la semilla se montan en solo lectura:** si cambia `riesgo.joblib`, basta con `docker compose restart app`.
- El esquema SQL, las migraciones de Django y la carga de la semilla corren solos al arrancar `app` (por `entrypoint.sh`), después de que `db` está sano.

---

## 8. Variables de entorno: un archivo por servicio

Cada servicio recibe solo sus variables (`docs/DECISIONES.md` S1). Copiar cada ejemplo y completar.
**Los `infra/env/*.env` y `infra/.env` nunca se suben al repositorio** (están en `.gitignore`).

| Archivo | Servicio | Variables |
|---|---|---|
| `infra/env/db.env` | `db` | `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_APP_USER`, `POSTGRES_APP_PASSWORD` |
| `infra/env/app.env` | `app` (y `pruebas_db`) | `DATABASE_URL` (`mandale_app`), `DATABASE_ADMIN_URL` (solo scripts de arranque), `POSTGRES_APP_PASSWORD`, `POSTGRES_LECTURA_PASSWORD`, `DJANGO_*`, `JWT_SIGNING_KEY`, `DEMO_PASSWORD`, `SERVICE_KEY`, `GEMINI_API_KEY`, `TELEGRAM_TOKEN` (avisos, contrato §8.5), `MODELO_PATH`, `SEMILLA_PATH`, `LOG_LEVEL` |
| `infra/env/bot.env` | `bot` | `TELEGRAM_TOKEN`, `SERVICE_KEY`, `BOT_USERNAME`, `USE_MOCK`, `LOG_LEVEL` |
| `infra/.env` (opcional) | el compose | `DOMINIO` (por defecto `:80`) |

- La contraseña de `mandale_app` va igual en `db.env` (`POSTGRES_APP_PASSWORD`), en `app.env` (`POSTGRES_APP_PASSWORD`) y dentro de `DATABASE_URL`.
- `SERVICE_KEY` y `TELEGRAM_TOKEN` van con el mismo valor en `app.env` y `bot.env`.
- **`app` en `DJANGO_ALLOWED_HOSTS`** es obligatorio: el bot llama al backend como `http://app:8000`.
- En local: `DJANGO_ALLOWED_HOSTS=localhost,app` y `DJANGO_CSRF_TRUSTED_ORIGINS=http://localhost`.
- Comprobar el aislamiento: `docker compose exec bot env` no muestra `POSTGRES_*`, `DATABASE_*`, `JWT_SIGNING_KEY`, `DEMO_PASSWORD` ni `GEMINI_API_KEY`.

---

## 9. Comandos

### En local

```bash
cd infra
for s in db app bot; do cp env/$s.env.example env/$s.env; done   # completar
docker compose up -d --build
docker compose ps              # app "healthy", bot y web "running"
curl http://localhost/api/salud
# Swagger: http://localhost/api/docs
```

### En Lightsail (primera vez)

Requisitos previos: Docker instalado, swap de 2 GB, IP estática, firewall con 22, 80 y 443, y DuckDNS apuntando a la IP.

```bash
git clone https://github.com/<equipo>/mandale.git
cd mandale/infra
cp .env.example .env && nano .env        # DOMINIO real
for s in db app bot; do cp env/$s.env.example env/$s.env; done && nano env/*.env   # secretos
docker compose up -d --build
docker compose logs -f web               # confirmar que Caddy obtuvo el certificado
curl https://<DOMINIO>/api/salud
```

### Django dentro del contenedor

```bash
docker compose exec app python manage.py createsuperuser    # acceso a /admin
docker compose exec app python manage.py makemigrations     # solo en desarrollo
docker compose exec app python manage.py shell
```

> Las migraciones se generan en desarrollo y **se suben al repositorio**. En el servidor solo se aplican (`migrate` corre en el `entrypoint.sh`).

### Actualizar

```bash
cd mandale && git pull
cd infra && docker compose up -d --build
```

### Útiles

```bash
docker compose logs -f app
docker compose restart app                 # tras cambiar riesgo.joblib
docker compose down                        # detener (los volúmenes se conservan)
sh ../db/herramientas/respaldar.sh                  # respaldo en respaldos/ (fuera del repositorio)
sh ../db/herramientas/reiniciar_demo.sh --guardar   # una vez, con la base recién cargada
sh ../db/herramientas/reiniciar_demo.sh             # reiniciar la demo (docs/DECISIONES.md D2)
docker compose exec db psql -U mandale_admin -d mandale                            # consola SQL
```

---

## 10. Cuidados

- **Memoria (instancia de 1 GB):** `npm ci` y `npm run build` son lo más pesado. Si la compilación falla en el servidor, compilar la imagen `web` en un computador y subirla a un registro (por ejemplo, GitHub Container Registry).
- **Memoria (1 GB):** PostgreSQL configurado con `shared_buffers=128MB` y máximo 30 conexiones; Gunicorn con 2 workers. Con el swap de 2 GB alcanza; si la instancia se queda corta, pasar al plan de 2 GB.
- **Cada worker de Gunicorn carga su copia del modelo** `riesgo.joblib`; es pequeño, pero no subir a más de 2 workers en 1 GB.
- **`DJANGO_DEBUG=false` en el servidor:** con `true` se exponen trazas y configuración.
- **Llamadas al LLM con tiempo de espera** (por ejemplo, 15 s) y respuesta de respaldo; Gunicorn corta a los 60 s.
- **Sin secretos en imágenes:** las claves entran solo por `env_file` (uno por servicio), nunca con `COPY` ni `ARG`. El `collectstatic` del Dockerfile usa una clave falsa solo para compilar.
- **Logs sin datos sensibles:** no registrar textos de mensajes, montos ni tokens.
- **Snapshot de Lightsail** cuando todo funcione, antes de la demo, y `respaldos/semilla.dump` probado con `reiniciar_demo.sh`.
- **Al terminar la evaluación:** `docker compose down -v` (borra también los volúmenes), y eliminar la instancia y la IP estática.

---

## 11. Lista de verificación

- [ ] `docker compose up -d --build` termina sin errores
- [ ] `docker compose ps`: `app` healthy, `bot` y `web` running
- [ ] `https://<DOMINIO>/` carga la PWA
- [ ] `https://<DOMINIO>/api/salud` responde `{"ok": true}`
- [ ] `https://<DOMINIO>/api/docs` muestra Swagger con los contratos
- [ ] `https://<DOMINIO>/admin` carga con estilos
- [ ] `POST /api/auth/token` con Valeria devuelve `access` y la cookie `__Host-mandale_refresh` con `HttpOnly; Secure; SameSite=Strict`
- [ ] Recargar la PWA mantiene la sesión (renovación con la cookie)
- [ ] La PWA se puede instalar en el celular (requiere HTTPS)
- [ ] El bot responde `/ayuda` en Telegram
- [ ] `docker compose ps`: `db` healthy
- [ ] `docker compose exec db psql ... -c "\dt mandale.*"` lista las tablas del negocio
- [ ] Tras `docker compose restart`, los datos siguen en la base
- [ ] `infra/.env` e `infra/env/*.env` no aparecen en `git status`
