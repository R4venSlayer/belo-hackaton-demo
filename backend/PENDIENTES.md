# Pendientes de backend/

Contrato vigente: `docs/contratos_api.md`. Configuración base: `infra/CONTENEDORES.md` §5.

## Hecho al aplicar contratos_api.md (configuración, no endpoints)

- `settings.py` según CONTENEDORES §5: JWT (simplejwt con rotación y lista negra), Argon2,
  `IsAuthenticated` por defecto, tasa `auth` 5/min, `COERCE_DECIMAL_TO_STRING = False`,
  cookies `Secure`, `DEMO_PASSWORD` y `JWT_SIGNING_KEY` desde el entorno.
- `apps/telegram/autenticacion.py`: `ClaveServicio` valida `X-Service-Key` (401 `no_autorizado`)
  y deja el `chat_id` en `request.user`.
- `apps/cuentas/errores.py`: formato §3 (`error`, `mensaje`, `detalles`); traduce los códigos de DRF
  a los del contrato (`no_autorizado`, `prohibido`, `no_encontrado`, `demasiados_intentos`,
  `datos_invalidos`) y respeta los códigos propios de cada excepción.
- **Decisión:** Swagger se sirve con `drf-spectacular-sidecar` y `SpectacularSwaggerSplitView`,
  porque la CSP de Caddy (`script-src 'self'`) bloquea el CDN y los scripts en línea.
- Orden de arranque (`entrypoint.sh`): `migrate` → `crear_bd.py` → `cargar_semilla` (db/PLAN.md, Hito 10).

## Por implementar (contrato)

- §2.1 `POST /api/auth/token`, `/api/auth/token/renovar`, `/api/auth/salir` y `GET /api/me`:
  refresh solo en la cookie `__Host-mandale_refresh` (settings `REFRESH_COOKIE`), nunca en el cuerpo;
  `X-Requested-With: mandale-pwa` obligatorio (403 `origen_no_permitido`);
  `ScopedRateThrottle` con `throttle_scope = "auth"`.
- §3 `token_expirado` y `sesion_expirada`: simplejwt devuelve `token_not_valid` tanto si el token
  venció como si es inválido; hay que distinguirlos en el manejador de errores.
- §2.3 `ClaveServicio`: traducir `X-Chat-Id` al usuario vinculado (`vinculo_telegram`) y responder
  403 `no_vinculado` en `/api/me/*`. Requiere las tablas del esquema `mandale`.
- §2.1 `cargar_semilla`: después de `cargar_csv.py`, crear el usuario de Django de cada usuaria con
  acceso (Valeria, `valeria@demo.mandale.test`) con `DEMO_PASSWORD` y llenar `usuario.auth_user_id`.
  Validar que `DEMO_PASSWORD` tenga al menos 12 caracteres.
- §4 a §10: catálogos, gestión, destinatarios, envíos, Telegram, IA y demo.
- §10 `DEMO_HABILITADA`: el contrato la menciona pero no está en `.env.example` ni en CONTENEDORES.
- `apps/telegram/permisos.py` (`EsBot`) quedó duplicado con `ClaveServicio`; decidir si se elimina
  (CONTENEDORES §3 todavía lo menciona).
