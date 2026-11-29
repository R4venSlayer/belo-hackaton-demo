#!/bin/sh
# Verificación del despliegue en la VM de GCP (corre en la VM: sh infra/gcp/verificar_vm.sh).
cd "$(dirname "$0")/.." || exit 1
echo "== contenedores"
sudo docker compose ps --format '{{.Name}} {{.Status}}'
echo "== salud del backend (desde la red interna)"
sudo docker compose exec -T app python -c "import urllib.request as u; print(u.urlopen('http://localhost:8000/api/salud').read().decode())"
echo "== personas de la semilla"
sudo docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "select count(*) from mandale.usuario; select count(*) from mandale.perfil_financiero; select count(*) from mandale.fondo"'
echo "== certificado de Caddy"
sudo docker compose logs web 2>&1 | grep -iE 'certificate obtained|obtaining|could not get certificate|error' | tail -4
echo "== cierre diario"
sudo docker compose logs scheduler 2>&1 | grep 'fecha ' | tail -1
