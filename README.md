# Mándale

[![CI](https://github.com/R4venSlayer/belo-hackaton-demo/actions/workflows/ci.yml/badge.svg)](https://github.com/R4venSlayer/belo-hackaton-demo/actions/workflows/ci.yml)

**Demo:** https://mandale.trebollabs.com · guion de 5 minutos: [docs/DEMO-5MIN.md](docs/DEMO-5MIN.md).
**Presentación:** [deck PDF](docs/presentacion/Mandale-deck.pdf) · [guion del deck](docs/presentacion/GUION-DECK.md) · [video de respaldo](docs/presentacion/demo-respaldo.mp4).

Backend Django + DRF sobre PostgreSQL 16, bot de Telegram y PWA (React + Vite), todo en Docker.
Guía completa: [infra/CONTENEDORES.md](infra/CONTENEDORES.md).
Contrato de la API (fuente de verdad para PWA, bot y backend): [docs/contratos_api.md](docs/contratos_api.md).
Cómo trabajar con agentes de IA: [docs/INSTRUCCIONES_AGENTE.md](docs/INSTRUCCIONES_AGENTE.md).
Decisiones vigentes (mandan sobre los planes): [docs/DECISIONES.md](docs/DECISIONES.md).
Estado y hallazgos de la revisión: [docs/OBSERVACIONES_Y_PENDIENTES.md](docs/OBSERVACIONES_Y_PENDIENTES.md).

## Requisitos

- Docker Engine y Docker Compose v2 (`docker compose`, con espacio).
  En Windows: Docker Desktop con WSL 2.

## Correr en local

```bash
cd infra
for s in db app bot; do cp env/$s.env.example env/$s.env; done   # completar (ver abajo)
docker compose up -d --build
docker compose ps         # db y app "healthy", bot y web "running"
curl http://localhost/api/salud
```

- PWA: http://localhost
- Swagger: http://localhost/api/docs
- Admin: http://localhost/admin (`docker compose exec app python manage.py createsuperuser`)
- Consola SQL: `docker compose exec db psql -U mandale_admin -d mandale`

### Variables de entorno: un archivo por servicio

Cada servicio recibe solo lo suyo ([docs/DECISIONES.md](docs/DECISIONES.md) S1). Ninguno de estos archivos se sube.

| Archivo | Para | Qué lleva |
|---|---|---|
| `infra/env/db.env` | PostgreSQL | usuario y contraseña de administrador, contraseña de `mandale_app` |
| `infra/env/app.env` | Django | `DATABASE_URL` (`mandale_app`), `DATABASE_ADMIN_URL` (solo scripts de arranque), claves de Django, JWT, `DEMO_PASSWORD`, `SERVICE_KEY`, Gemini y Telegram |
| `infra/env/bot.env` | Bot | `TELEGRAM_TOKEN`, `SERVICE_KEY`, `BOT_USERNAME`, `USE_MOCK`, `LOG_LEVEL` |
| `infra/.env` (opcional) | Caddy | `DOMINIO` (por defecto `:80`; en Lightsail el dominio real) |

- La contraseña de `mandale_app` va igual en `db.env`, en `app.env` (`POSTGRES_APP_PASSWORD`) y dentro de `DATABASE_URL`;
  la del administrador, dentro de `DATABASE_ADMIN_URL`. `SERVICE_KEY` y `TELEGRAM_TOKEN`, iguales en `app.env` y `bot.env`.
- En local: `DJANGO_ALLOWED_HOSTS=localhost,app` y `DJANGO_CSRF_TRUSTED_ORIGINS=http://localhost`.
- Comprobación: `docker compose exec bot env` no muestra variables de la base ni claves del backend.

## Demo pública temporal

Para mostrar la demo sin abrir puertos ni pagar hosting, se expone por un túnel de Cloudflare
(HTTPS en `mandale.trebollabs.com` o en una URL `trycloudflare.com`). Pasos, límites y cómo
apagarlo: [infra/DESPLIEGUE_TUNEL.md](infra/DESPLIEGUE_TUNEL.md).

## Estructura

| Carpeta | Contenido |
|---|---|
| `backend/` | Django (`config/`, `apps/`), `Dockerfile`, `entrypoint.sh` |
| `db/` | Scripts SQL del esquema `mandale` y herramientas ([db/PLAN.md](db/PLAN.md)) |
| `bot/` | Bot de Telegram (`python -m bot`, [bot/PLAN.md](bot/PLAN.md)) |
| `frontend/` | PWA React + Vite, servida por Caddy |
| `ml/` | `artefactos/riesgo.joblib` y `data/semilla/` (montados en solo lectura) |
| `infra/` | `docker-compose.yml`, `Caddyfile`, `postgres/init/`, `.env` (no se sube) |

## Base de datos

- Las tablas del negocio van en el esquema `mandale` y se crean con los scripts de `db/sql/`
  (`db/herramientas/crear_bd.py`). Django solo crea sus tablas (auth, admin, sesiones) en `public`.
- Al arrancar, `app` espera a PostgreSQL y corre, en este orden: `migrate` (tablas de Django, incluida
  `auth_user`) → `crear_bd.py` (esquema `mandale`, que referencia `auth_user`) → `cargar_semilla` → Gunicorn.
  Todo es repetible. Detalle en [db/README.md](db/README.md).
- `infra/postgres/init/01_usuario_app.sh` crea el usuario `mandale_app` **solo la primera vez**
  (volumen `pgdata` vacío). Si cambias su contraseña después, hazlo también con `ALTER ROLE`.
- `docker compose down -v` borra la base completa.

### Reiniciar la demo

No hay endpoint para reiniciar ([docs/DECISIONES.md](docs/DECISIONES.md) D2): se restaura un respaldo.

```bash
sh db/herramientas/reiniciar_demo.sh --guardar   # una vez, con la base recién cargada → respaldos/semilla.dump
sh db/herramientas/reiniciar_demo.sh             # detiene app y bot, restaura, arranca y verifica
```

`respaldos/` no se sube: los respaldos incluyen hashes de contraseñas.

### Pruebas

```bash
cd infra
docker compose --profile pruebas run --rm pruebas_db          # db/ (esquema, triggers, vistas, permisos, semilla)
# backend: Django crea la base de prueba, así que corre como administrador
docker compose exec app sh -c 'DATABASE_URL="$DATABASE_ADMIN_URL" python manage.py test apps --noinput'
cd ../frontend && npm run typecheck && npm run build           # PWA
```

## Datos de la demo

Todos los datos son simulados. La semilla (solo Valeria, con las cifras de los mockups) ya está
versionada en `ml/data/semilla/` (12 CSV, uno por tabla de `docs/modelo_datos.md`).
Para regenerarla o crear el set completo (300 usuarios, `ml/data/completo/`, no se versiona):

```bash
python ml/generar_datos.py --modo ambos --usuarios 300 --semilla 42 --salida ml/data
```

Solo usa la librería estándar de Python y verifica la integridad y las cifras de Valeria antes de escribir.

## Notas para el equipo

- **Migraciones:** se generan en desarrollo (`makemigrations`) y se suben al repo.
- **Modelo de riesgo:** si `ml/artefactos/riesgo.joblib` no existe, el backend arranca
  igual (solo reglas). Tras cambiarlo: `docker compose restart app`.
- Versiones de `xgboost`, `scikit-learn` y `joblib` en `backend/requirements.txt` deben ser
  idénticas a las del entorno de entrenamiento.
