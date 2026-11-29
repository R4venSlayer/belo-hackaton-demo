# Mándale en el hackatón: `mandale.trebollabs.com`

Despliegue temporal y sin costo: un túnel de Cloudflare desde este Mac al stack local.
No cambia la arquitectura ni los contenedores; el tráfico entra por el subdominio,
Cloudflare termina TLS y `cloudflared` lo entrega a Caddy en `localhost:8090`.

```
Internet → Cloudflare (TLS) → cloudflared (este Mac) → Caddy :8090 → app:8000 / db
```

- El bot de Telegram **no** hace parte de este despliegue.
- Sin `GEMINI_API_KEY`, el asistente usa su respaldo local.
- La PWA muestra la contraseña de la demo en la pantalla de acceso porque se compila
  con `infra/desplegar.sh`. Es una demo con datos simulados: cualquiera con la URL
  puede entrar. La contraseña no queda en el repositorio, pero sí en el bundle público.

## Estado actual

- Túnel `mandale` (`4cd8c7ff-6d72-46a6-9e0e-3da59d64afa9`), config en
  `~/.cloudflared/config.yml`; CNAME proxied `mandale.trebollabs.com`.
- `cloudflared` corre ahora como proceso en segundo plano de Hermes (persistente
  mientras viva la sesión). Los LaunchAgents ya están escritos en
  `~/Library/LaunchAgents/`, pero **hay que cargarlos desde Terminal.app**: el gateway
  de Hermes bloquea `launchctl`.
- El Mac está en batería y duerme al minuto de inactividad. Durante el jurado debe
  quedar conectado a corriente y con `caffeinate` activo (AC no duerme).
- Verificado el 28-11-2026: `/api/salud` → `{"ok":true}`, login 200 con cookie
  `__Host-mandale_refresh`, `/api/me` → Valeria, `sw.js` → `no-store` + `cf-cache-status:
  BYPASS`. `no-cache` no alcanzaba: Cloudflare lo cacheaba con `max-age=14400`.

## Requisitos

- Stack local arriba:
  `cd infra && docker compose -f docker-compose.yml -f compose.local.yml up -d`
  (el puerto 80 del host lo ocupa otro proyecto; Caddy queda en 8090).
- `env/app.env` con `DJANGO_ALLOWED_HOSTS` y `DJANGO_CSRF_TRUSTED_ORIGINS` que
  incluyan `mandale.trebollabs.com` (ya están).
- `cloudflared` en `~/.local/bin/cloudflared` y `~/.cloudflared/cert.pem`
  (el `tunnel login` se hace una sola vez).

## Compilar con la pista de acceso

```bash
sh infra/desplegar.sh
```

Lee `DEMO_PASSWORD` de `env/app.env`, reconstruye la imagen `web` con
`VITE_DEMO_PASSWORD` y reinicia `web` y `app`. Sin ese build-arg la pantalla de
acceso no muestra ninguna contraseña.

## Túnel (una sola vez)

```bash
cloudflared tunnel login          # autorizar el dominio trebollabs.com
cloudflared tunnel create mandale # imprime el UUID y crea ~/.cloudflared/<uuid>.json
cloudflared tunnel route dns mandale mandale.trebollabs.com
```

`~/.cloudflared/config.yml`:

```yaml
tunnel: 4cd8c7ff-6d72-46a6-9e0e-3da59d64afa9
credentials-file: /Users/sierra/.cloudflared/4cd8c7ff-6d72-46a6-9e0e-3da59d64afa9.json
ingress:
  - hostname: mandale.trebollabs.com
    service: http://localhost:8090
  - service: http_status:404
```

LaunchAgent `~/Library/LaunchAgents/com.trebol.mandale-tunnel.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.trebol.mandale-tunnel</string>
  <key>ProgramArguments</key>
  <array>
    <string>/Users/sierra/.local/bin/cloudflared</string>
    <string>tunnel</string>
    <string>--config</string>
    <string>/Users/sierra/.cloudflared/config.yml</string>
    <string>run</string>
    <string>mandale</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>/Users/sierra/Library/Logs/mandale-tunnel.log</string>
  <key>StandardErrorPath</key><string>/Users/sierra/Library/Logs/mandale-tunnel.log</string>
</dict>
</plist>
```

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.trebol.mandale-tunnel.plist
```

`caffeinate` para que el Mac no duerma por inactividad,
`~/Library/LaunchAgents/com.trebol.mandale-awake.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.trebol.mandale-awake</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/caffeinate</string>
    <string>-i</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
</dict>
</plist>
```

Cargar ambos **desde Terminal.app** (el gateway de Hermes rechaza `launchctl`):

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.trebol.mandale-tunnel.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.trebol.mandale-awake.plist
```

## Mantenerlo arriba durante el jurado

- El Mac debe quedar encendido, despierto y con red: el acceso presencial y el remoto
  dependen de este equipo. Cerrar la tapa lo suspende.
- `caffeinate -i` mientras dure la demo evita el sueño por inactividad.
- El agente tiene `KeepAlive`: si `cloudflared` se cae, launchd lo levanta.
- Si Docker se detiene, el túnel responde 502; el túnel no reinicia los contenedores.

## Verificar

```bash
curl -s https://mandale.trebollabs.com/api/salud          # {"ok":true}
curl -sI https://mandale.trebollabs.com/ | head -5        # 200 por HTTPS
curl -sI https://mandale.trebollabs.com/sw.js | grep -i cache-control  # no-store + BYPASS
dig +short @1.1.1.1 mandale.trebollabs.com                # IPs de Cloudflare
```

- Login: `valeria@demo.mandale.test` + la contraseña que muestra el acceso.
- Si macOS conserva un NXDOMAIN viejo del subdominio, `dig @1.1.1.1` lo confirma y
  `curl --resolve mandale.trebollabs.com:443:<ip>` evita la caché local.

## Apagar y retirar

```bash
launchctl bootout gui/$(id -u)/com.trebol.mandale-tunnel
cloudflared tunnel delete mandale    # el CNAME se borra aparte, en el dashboard
```

Los contenedores se bajan con `docker compose ... down` (sin `-v` para conservar los datos).

## Si el Mac no puede quedar encendido

La alternativa es una nube gratuita con la aplicación siempre disponible
(Render/Cloud Run + Neon). Requiere una imagen combinada de Caddy + Django, una base
externa y entre 1 y 2 horas de montaje; no está implementada. El túnel es la opción
elegida para el hackatón.
