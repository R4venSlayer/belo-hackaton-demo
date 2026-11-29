# Operación de la demo

> URL: **https://mandale.trebollabs.com** · Login: `valeria@demo.mandale.test` + la pista que muestra el acceso.
> Este documento es para el operador, no para el jurado. El guion está en [`DEMO-5MIN.md`](DEMO-5MIN.md).

## Cómo está montado

```
Internet → Cloudflare → cloudflared (LaunchAgent) → Caddy :8095 → app:8000 → Postgres
```

| Pieza | Dónde |
|---|---|
| Túnel | LaunchAgent `com.trebol.mandale-tunnel`, config `~/.cloudflared/config.yml` → `localhost:8095` |
| Rediseño | contenedor `mandale-ui-test` (Caddy, `--restart unless-stopped`, monta `frontend/dist`) |
| API | `infra-app-1` (imagen `infra-app`, código de `feat/fase-0-ui`) |
| Base | `infra-db-1`, volumen `infra_pgdata` |
| Semilla | `respaldos/semilla.dump` (pg_dump de la semilla limpia) |
| Sueño | LaunchAgent `com.trebol.mandale-awake` (`caffeinate -i`) |

El bot de Telegram corre, pero **no forma parte del pitch**.

## Verificar antes de entrar

```bash
sh .worktrees/fase-0-ui/infra/verificar_demo.sh
```

Debe terminar en `DEMO LISTA`. Comprueba contenedores, API local y pública, manifest,
`share_target`, `sw.js` sin caché y el LaunchAgent del túnel.

## Reiniciar a la semilla limpia

La base actual está sembrada con Valeria, Mamá, Carlos y Diego. Para dejarla como recién
instalada después de ensayar, desde el checkout principal (allí viven `infra/env/` y
`respaldos/`):

```bash
sh db/herramientas/reiniciar_demo.sh
```

Detiene la app, restaura `respaldos/semilla.dump`, la vuelve a levantar y corre los 6 chequeos
del libro mayor. Tarda unos segundos y la URL pública queda en 502 durante el reinicio.

Si el respaldo no existe, se puede volver a tomar desde una base limpia:

```bash
sh db/herramientas/reiniciar_demo.sh --guardar
```

El script detecta si la imagen del bot existe; si no, arranca solo la app.

**No hay endpoint de reinicio** (decisión D2): es una operación de administración.

## Si la URL no responde

1. `docker ps` → deben estar `infra-app-1`, `infra-db-1`, `mandale-ui-test`.
2. `launchctl print gui/$(id -u)/com.trebol.mandale-tunnel | grep state` → `running`.
3. Si el túnel está caído:
   ```bash
   launchctl kickstart -k gui/$(id -u)/com.trebol.mandale-tunnel
   tail -20 ~/Library/Logs/mandale-tunnel.log
   ```
4. Si la app o la base están caídas:
   ```bash
   cd infra && docker compose -f docker-compose.yml -f compose.local.yml up -d --no-build db app web
   ```
5. Si el contenedor de 8095 desapareció:
   ```bash
   cd /Users/sierra/Code/belo-hackaton-demo
   docker run -d --name mandale-ui-test --restart unless-stopped \
     --network infra_default -p 8095:80 -e 'DOMINIO=:80' \
     -v "$PWD/.worktrees/fase-0-ui/frontend/dist:/srv:ro" \
     -v "$PWD/infra/Caddyfile:/etc/caddy/Caddyfile:ro" caddy:2-alpine
   ```

## Desplegar cambios

**Frontend** (el contenedor monta `dist`, no hay que reconstruir imagen):

```bash
cd .worktrees/fase-0-ui/frontend
VITE_DEMO_PASSWORD="$(awk -F= '/^DEMO_PASSWORD=/{print substr($0,index($0,"=")+1)}' \
  /Users/sierra/Code/belo-hackaton-demo/infra/env/app.env)" \
VITE_DISPOSITIVO_DEMO="f47ac10b-58cc-4372-a567-0e02b2c3d479" \
  npm run build
```

**Backend** (la imagen se construye desde la raíz del worktree):

```bash
cd /Users/sierra/Code/belo-hackaton-demo
docker build -f .worktrees/fase-0-ui/backend/Dockerfile -t infra-app-branch .worktrees/fase-0-ui
docker tag infra-app-branch infra-app
cd infra && docker compose -f docker-compose.yml -f compose.local.yml up -d --no-build --force-recreate app
```

## Antes de la demo

- Mac **enchufado** y despierto; `caffeinate` corriendo.
- Red del lugar probada; plan B con hotspot.
- `DEMO-5MIN.md` abierto y el teléfono a 390 px.
- Semilla limpia y `verificar_demo.sh` en verde.
- No mostrar Telegram ni prometer un despliegue en la nube: esto es un túnel al Mac.
