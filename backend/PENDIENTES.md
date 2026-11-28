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

## Hecho al aplicar docs/DECISIONES.md (28-11-2026)

- **D10:** se borró `apps/telegram/permisos.py` (`EsBot`). El bot se autentica solo con `ClaveServicio`;
  las vistas usan `IsAuthenticated`. Ninguna vista ni prueba lo importaba.
- **S2:** `handler404` y `handler500` (`apps/cuentas/errores.py`, registrados en `config/urls.py`): bajo
  `/api` responden `{"error": "no_encontrado" | "error_interno", "mensaje": ...}`; fuera de `/api`, la
  respuesta normal de Django. El 500 no incluye traza ni datos. Pruebas: `apps/cuentas/tests/test_errores.py`
  (`docker compose exec app python manage.py test apps`, 4 pruebas, sin base de datos).
- **S1:** Django se conecta con `DATABASE_URL` (`mandale_app`); los scripts de arranque usan
  `DATABASE_ADMIN_URL`. El `entrypoint.sh` quita `DATABASE_ADMIN_URL`, `POSTGRES_APP_PASSWORD` y
  `POSTGRES_LECTURA_PASSWORD` del entorno antes de arrancar Gunicorn.
- **D7:** `preferencia.actualizado_en` lo pone un trigger de la base; no hace falta escribirlo en el PATCH.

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
- §4 a §9: catálogos, gestión, destinatarios, envíos, Telegram e IA. Ya no hay endpoint de demo (§10, D2).

## Reglas de docs/DECISIONES.md para los endpoints que faltan

- **D1:** la tasa siempre desde `v_tasa_vigente` (la última de la serie); nunca `vigente_desde <= now()`.
- **D3:** `GET /api/me/movimientos` solo `completada` (ya lo hace `v_movimiento`); endpoint nuevo
  `GET /api/envios?estado=pausada` (contrato §7.10), PWA o bot vinculado, solo lectura.
- **D4:** al confirmar el token de vinculación, desactivar el vínculo activo de la persona y crear el nuevo
  en la misma transacción (la base lo exige con `uq_vinculo_usuario_activo`).
- **D5:** la evaluación que vale es la más reciente de la operación.
- **D6:** operaciones y asientos solo con `fn_registrar_operacion`; ante `UniqueViolation` (23505) por dos
  llamadas simultáneas con la misma clave, reintentar una vez.
