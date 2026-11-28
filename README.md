# Mándale

Backend Django + DRF, bot de Telegram y PWA (React + Vite), todo en Docker.
Guía completa: [docs/CONTENEDORES.md](docs/CONTENEDORES.md).

## Requisitos

- Docker Engine y Docker Compose v2 (`docker compose`, con espacio).
  En Windows: Docker Desktop con WSL 2.

## Correr en local

```bash
cd infra
cp ../.env.example .env   # completar: DOMINIO=:80, DJANGO_SECRET_KEY, SERVICE_KEY...
docker compose up -d --build
docker compose ps         # app "healthy", bot y web "running"
curl http://localhost/api/salud
```

- PWA: http://localhost
- Swagger: http://localhost/api/docs
- Admin: http://localhost/admin (`docker compose exec app python manage.py createsuperuser`)

En local usar `DJANGO_ALLOWED_HOSTS=localhost,app` y `DJANGO_CSRF_TRUSTED_ORIGINS=http://localhost`.

## Estructura

| Carpeta | Contenido |
|---|---|
| `backend/` | Django (`config/`, `apps/`), `Dockerfile`, `entrypoint.sh` |
| `bot/` | Bot de Telegram (`python -m bot`) |
| `frontend/` | PWA React + Vite, servida por Caddy |
| `ml/` | `artefactos/riesgo.joblib` y `data/semilla/` (montados en solo lectura) |
| `infra/` | `docker-compose.yml`, `Caddyfile`, `.env` (no se sube) |

## Notas para el equipo

- **Primer `npm install`:** subir `frontend/package-lock.json` al repo. Mientras no exista,
  el Dockerfile usa `npm install` en lugar de `npm ci` y el build no es 100 % reproducible.
- **Migraciones:** se generan en desarrollo (`makemigrations`) y se suben al repo.
- **Modelo de riesgo:** si `ml/artefactos/riesgo.joblib` no existe, el backend arranca
  igual (solo reglas). Tras cambiarlo: `docker compose restart app`.
- Versiones de `xgboost`, `scikit-learn` y `joblib` en `backend/requirements.txt` deben ser
  idénticas a las del entorno de entrenamiento.
