# Mándale

Backend Django + DRF sobre PostgreSQL 16, bot de Telegram y PWA (React + Vite), todo en Docker.
Guía completa: [infra/CONTENEDORES.md](infra/CONTENEDORES.md).
Contrato de la API (fuente de verdad para PWA, bot y backend): [docs/contratos_api.md](docs/contratos_api.md).
Cómo trabajar con agentes de IA: [docs/INSTRUCCIONES_AGENTE.md](docs/INSTRUCCIONES_AGENTE.md).

## Requisitos

- Docker Engine y Docker Compose v2 (`docker compose`, con espacio).
  En Windows: Docker Desktop con WSL 2.

## Correr en local

```bash
cd infra
cp ../.env.example .env   # completar: DOMINIO=:80, claves de Django, PostgreSQL y SERVICE_KEY
docker compose up -d --build
docker compose ps         # db y app "healthy", bot y web "running"
curl http://localhost/api/salud
```

- PWA: http://localhost
- Swagger: http://localhost/api/docs
- Admin: http://localhost/admin (`docker compose exec app python manage.py createsuperuser`)
- Consola SQL: `docker compose exec db psql -U mandale_admin -d mandale`

En local usar `DJANGO_ALLOWED_HOSTS=localhost,app` y `DJANGO_CSRF_TRUSTED_ORIGINS=http://localhost`.
En `DATABASE_URL` va la misma contraseña que en `POSTGRES_PASSWORD`.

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
- Al arrancar, `app` espera a PostgreSQL, corre `migrate`, aplica el esquema y carga la semilla.
  Mientras `crear_bd.py` y `cargar_csv.py` no existan (hitos 1 y 7 de `db/PLAN.md`), esos pasos se omiten.
- `infra/postgres/init/01_usuario_app.sh` crea el usuario `mandale_app` **solo la primera vez**
  (volumen `pgdata` vacío). Si cambias su contraseña después, hazlo también con `ALTER ROLE`.
- `docker compose down -v` borra la base completa.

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
- **Pruebas del backend** (sobre PostgreSQL, dentro del contenedor; usan el usuario administrador
  porque Django crea una base de prueba):
  `docker compose exec -e POSTGRES_APP_USER=mandale_admin -e POSTGRES_APP_PASSWORD=<POSTGRES_PASSWORD> -e CACHE_DIR=/tmp/cache-tests app python manage.py test apps`
- **Pruebas de la base** (scripts de `db/`, sobre una base temporal):
  `docker compose run --rm --no-deps --entrypoint sh app -c "pip install --user -q pytest && python -m pytest db/tests -q"`
- **Usuario demo:** la semilla crea los accesos con dominio `@demo.mandale.test` de `ml/data/semilla/usuario.csv`. Valeria inicia
  sesión con `valeria@demo.mandale.test` y la contraseña de `DEMO_PASSWORD` (mínimo 12 caracteres).
- **IA:** Gemini (`GEMINI_API_KEY`, `GEMINI_MODEL`). Sin clave o ante una falla del proveedor, los endpoints de IA responden 503.
- **Modelo de riesgo:** si `ml/artefactos/riesgo.joblib` no existe, el backend arranca
  igual (solo reglas). Tras cambiarlo: `docker compose restart app`.
- Versiones de `xgboost`, `scikit-learn` y `joblib` en `backend/requirements.txt` deben ser
  idénticas a las del entorno de entrenamiento.
