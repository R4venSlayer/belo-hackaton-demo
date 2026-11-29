# Mándale en Google Cloud: una VM con docker compose

Despliegue persistente sin cambios de código: la misma `infra/docker-compose.yml` (db, app, scheduler, bot y web)
corre en una VM de Compute Engine. Caddy (`web`) obtiene el certificado HTTPS de Let's Encrypt solo, con el dominio
de `DOMINIO`.

```
Internet → mandale.duckdns.org (34.95.236.153) → VM mandale-vm → Caddy :80/:443 → app:8000 / db
```

## Recursos (proyecto `mandale-demo`)

| Recurso | Nombre | Detalle |
|---|---|---|
| Proyecto | `mandale-demo` | Facturación: "Mi cuenta de facturación" |
| VM | `mandale-vm` | e2-medium (2 vCPU, 4 GB) + 2 GB de swap, Ubuntu 24.04, disco pd-balanced de 30 GB, zona `southamerica-east1-a` |
| IP estática | `mandale-ip` | `34.95.236.153` (región `southamerica-east1`) |
| Firewall | `mandale-web` | tcp:80 y tcp:443 hacia la etiqueta `mandale-web` |
| Dominio | `mandale.duckdns.org` | Registro A → `34.95.236.153` (se configura en duckdns.org) |

Costo estimado: unos 42 USD al mes con la VM encendida (e2-medium ~37 + disco ~5; la IP estática no se cobra mientras
está asignada a una VM encendida). Con la VM apagada se cobran el disco y la IP reservada.

## Cómo se creó (una sola vez)

```powershell
gcloud projects create mandale-demo --name="Mandale demo"
gcloud billing projects link mandale-demo --billing-account=<CUENTA>
gcloud config set project mandale-demo
gcloud services enable compute.googleapis.com
gcloud compute addresses create mandale-ip --region southamerica-east1
gcloud compute firewall-rules create mandale-web --allow tcp:80,tcp:443 --target-tags mandale-web
gcloud compute instances create mandale-vm --zone southamerica-east1-a --machine-type e2-medium `
  --image-family ubuntu-2404-lts-amd64 --image-project ubuntu-os-cloud --boot-disk-size 30GB `
  --boot-disk-type pd-balanced --address 34.95.236.153 --tags mandale-web `
  --metadata-from-file startup-script=infra/gcp/inicio_vm.sh
```

`infra/gcp/inicio_vm.sh` instala Docker y Compose v2 desde los repositorios de Ubuntu y crea el swap.

## Código y secretos en la VM

- **Código**: `git clone` del repositorio en `/opt/mandale/app`. La rama desplegada se ve con `git -C /opt/mandale/app branch --show-current`.
- **Secretos**: `infra/env/{app,bot,db}.env` se copian desde el equipo del equipo con `gcloud compute scp`, con permisos 600. **Nunca van al repositorio.**
  - En la VM, `app.env` agrega `mandale.duckdns.org` a `DJANGO_ALLOWED_HOSTS` y `https://mandale.duckdns.org` a `DJANGO_CSRF_TRUSTED_ORIGINS`, con `DJANGO_DEBUG=false`.
- **Compose**: `infra/.env` en la VM solo tiene `DOMINIO=mandale.duckdns.org`, `VITE_DISPOSITIVO_DEMO` (el dispositivo fijo de la semilla) y `RELOJ_DEMO` vacío.
- **Contraseña de la demo**: no se compila en la PWA. Para mostrarla en la pantalla de acceso, como en el túnel, hay que pasar `VITE_DEMO_PASSWORD` al build de `web`. Queda pública en el bundle.

## Operación

```powershell
# Entrar a la VM
gcloud compute ssh mandale-vm --zone southamerica-east1-a

# Actualizar a la última versión de la rama y reconstruir (en la VM)
cd /opt/mandale/app && git pull && cd infra && sudo docker compose up -d --build

# Estado: contenedores, salud, semilla, certificado y último cierre diario (en la VM)
sh /opt/mandale/app/infra/gcp/verificar_vm.sh

# Reloj de la demo (en la VM, desde infra/)
sudo ./reloj_demo.sh 2026-12-01T19:00:00-03:00
sudo ./reloj_demo.sh real

# Apagar y encender la VM (desde tu equipo; apagada no cobra CPU ni RAM)
gcloud compute instances stop mandale-vm --zone southamerica-east1-a
gcloud compute instances start mandale-vm --zone southamerica-east1-a
```

La base vive en el volumen `pgdata` de la VM: sobrevive a reinicios y a `docker compose up --build`. Para volver a la
semilla: `db/herramientas/reiniciar_demo.sh` en la VM.

## Pendiente

- **Respaldos de la base**: no hay. Para una demo alcanza; para algo más, programar `db/herramientas/respaldar.sh` y
  copiar el archivo a Cloud Storage.
- **Secretos de producción**: la VM usa los mismos secretos del entorno local. Antes de un uso real, generar nuevos
  (`DJANGO_SECRET_KEY`, `JWT_SIGNING_KEY`, contraseñas de la base, `SERVICE_KEY`).
- **Bot de Telegram**: corre en la VM. Si el mismo `TELEGRAM_TOKEN` también corre en otro equipo con long polling,
  Telegram entrega cada mensaje a uno solo de los dos: hay que dejarlo encendido en un solo lugar.
