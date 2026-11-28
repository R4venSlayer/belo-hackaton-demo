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

# Archivos estáticos del admin (los sirve WhiteNoise).
# collectstatic no se conecta a la base: las variables de PostgreSQL son de relleno.
RUN DJANGO_SECRET_KEY=build-only JWT_SIGNING_KEY=build-only \
    POSTGRES_DB=x POSTGRES_APP_USER=x POSTGRES_APP_PASSWORD=x \
    python manage.py collectstatic --noinput

# Usuario sin privilegios. sed elimina CRLF por si el repo se clonó en Windows sin .gitattributes.
RUN useradd --create-home appuser \
 && sed -i 's/\r$//' /app/entrypoint.sh \
 && chmod +x /app/entrypoint.sh
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/salud')" || exit 1

ENTRYPOINT ["/app/entrypoint.sh"]
# 2 workers con hilos (PostgreSQL admite concurrencia); timeout amplio por las llamadas al LLM
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", \
     "--workers", "2", "--threads", "4", "--timeout", "60", \
     "--access-logfile", "-"]
