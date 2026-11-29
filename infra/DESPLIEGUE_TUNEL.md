# Demo pública temporal con Cloudflare Tunnel

Objetivo: mostrar la demo por HTTPS sin abrir puertos y sin pagar hosting, mientras dure el
hackatón. El tráfico entra por Cloudflare y sale desde este equipo; no se publica ninguna IP.

## Arquitectura

```
Internet → Cloudflare (TLS, trebollabs.com) → cloudflared → Caddy (web) → Django
```

- **Cloudflare** termina el TLS y aplica el dominio. Es la única pieza en la nube.
- **cloudflared** abre una conexión saliente; no hace falta abrir puertos ni IP fija.
- **Caddy** (`web`) sigue sirviendo la PWA y `/api` en el mismo origen, así que la cookie
  `__Host-mandale_refresh`, la CSP y las rutas relativas funcionan sin cambios.

Como todo depende del equipo local, la URL responde solo mientras el equipo esté despierto y
Docker Desktop esté corriendo. Es una demo, no un entorno de producción.

## Estado actual

- **Túnel rápido (sin cuenta):** contenedor `mandale-quick-tunnel`, apuntando a
  `http://host.docker.internal:8090`. Da una URL `https://<aleatoria>.trycloudflare.com`.
  Sirve para hoy; si el contenedor se recrea, la URL cambia.
- **Dominio propio (recomendado para la demo):** `mandale.trebollabs.com`. Requiere autorizar
  `cloudflared` una vez con la cuenta dueña de la zona.

```bash
# URL del túnel rápido
docker logs mandale-quick-tunnel 2>&1 | grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' | head -1

# Apagarlo
docker rm -f mandale-quick-tunnel
```

`DJANGO_ALLOWED_HOSTS` incluye `.trycloudflare.com` y `mandale.trebollabs.com`, y
`DJANGO_CSRF_TRUSTED_ORIGINS` incluye `https://mandale.trebollabs.com`. Si el túnel rápido
cambia de URL, hay que agregar el origen exacto en `infra/env/app.env` y recrear `app`:

```bash
cd infra && docker compose up -d --force-recreate app
```

## Cambiar a `mandale.trebollabs.com`

Requisitos: sesión en el panel de Cloudflare con la cuenta que administra `trebollabs.com`.

### Opción A: crear el túnel desde el panel (más simple)

1. Zero Trust → Networks → Tunnels → **Create a tunnel** → Cloudflared → nombre `mandale-demo`.
2. Copiar el **token** del conector.
3. En **Public hostname**: `mandale.trebollabs.com` → `http://web:80`. (Cloudflare crea el CNAME.)
4. Guardar el token en `infra/.env` (no se sube) y arrancar el conector:

```bash
echo 'TUNNEL_TOKEN=<token>' >> infra/.env
cd infra && docker compose --profile tunnel up -d tunnel
curl -s https://mandale.trebollabs.com/api/salud   # {"ok":true}
```

### Opción B: crear el túnel por comandos

`cloudflared` va en `.deploy/` (ignorado por git). Si no está:

```bash
mkdir -p .deploy/bin .deploy/cf-home
curl -fsSL -o .deploy/bin/cf.tgz \
  https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-arm64.tgz
tar -xzf .deploy/bin/cf.tgz -C .deploy/bin && rm .deploy/bin/cf.tgz
chmod +x .deploy/bin/cloudflared
```

1. Autorizar una vez (abre el navegador; elegir la cuenta de `trebollabs.com` y la zona):

```bash
export HOME=$PWD/.deploy/cf-home
.deploy/bin/cloudflared tunnel login
```

2. Crear el túnel y el DNS:

```bash
.deploy/bin/cloudflared tunnel create mandale-demo
.deploy/bin/cloudflared tunnel route dns mandale-demo mandale.trebollabs.com
.deploy/bin/cloudflared tunnel token mandale-demo
```

3. Configurar el hostname público en el panel (Zero Trust → Networks → Tunnels → `mandale-demo`
   → Public hostname): `mandale.trebollabs.com` → `http://web:80`.

4. Guardar el token y arrancar el conector (igual que en la opción A):

```bash
echo 'TUNNEL_TOKEN=<token>' >> infra/.env
cd infra && docker compose --profile tunnel up -d tunnel
```

El servicio `tunnel` está detrás del perfil `tunnel`, así que no arranca con
`docker compose up -d`; hay que pedirlo explícitamente para no depender del túnel en local.

## Bot y asistente

- **Bot de Telegram:** sin `TELEGRAM_TOKEN` no arranca (`docker compose up -d bot` falla).
  Cuando exista el token, completar `infra/env/bot.env` y `infra/env/app.env` (mismo valor) y
  `docker compose up -d bot`. El bot llama a la API por la red interna (`http://app:8000/api`),
  así que no necesita pasar por el túnel.
- **Asistente (Gemini):** sin `GEMINI_API_KEY`, `INTEGRACIONES_OFFLINE=true` deja el respaldo
  de reglas locales; la PWA funciona igual. Para usar el LLM: clave en `infra/env/app.env`,
  `INTEGRACIONES_OFFLINE=false` y `docker compose up -d --force-recreate app`.

## Antes de presentar

- Mantener el equipo despierto y Docker Desktop abierto.
- Probar `https://<hostname>/api/salud`, entrar a la PWA y recargar (la sesión debe renovarse
  con la cookie).
- Reiniciar los datos de la demo: `sh db/herramientas/reiniciar_demo.sh` (detiene `app` y `bot`).
- Al terminar: `docker compose down` y borrar el túnel desde el panel
  (`cloudflared tunnel delete mandale-demo` si se creó por comandos).

## Límites conocidos

- La disponibilidad depende del equipo y de la red local; no hay alta disponibilidad.
- El túnel rápido no da una URL estable: es solo para pruebas.
- No hay respaldos fuera del equipo; `respaldos/` sigue sin subirse.
- Los accesos usan la contraseña de demo del contrato; no hay datos reales.
