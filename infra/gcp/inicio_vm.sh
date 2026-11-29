#!/bin/sh
# Script de arranque de la VM de GCP (metadata startup-script). Idempotente: corre en cada arranque.
# Instala Docker y Compose v2 desde los repositorios de Ubuntu y deja 2 GB de swap para compilar la PWA.
set -eu

if ! command -v docker >/dev/null 2>&1; then
    apt-get update
    DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io docker-compose-v2 git
    systemctl enable --now docker
fi

if [ ! -f /swapfile ]; then
    fallocate -l 2G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile
    swapon /swapfile
    echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

mkdir -p /opt/mandale
