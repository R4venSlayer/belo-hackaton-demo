# Backend: estado del contrato

Contrato vigente: `docs/contratos_api.md`. Decisiones: `docs/DECISIONES.md`. Configuración base: `infra/CONTENEDORES.md` §5.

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

- **D10:** se borró `apps/telegram/permisos.py` (`EsBot`). El bot se autentica solo con `ClaveServicio`.
  Los permisos de la tabla §2.4 (`SoloPersona`, `PersonaOBotVinculado`, `SoloBot`, `Cualquiera`) viven en
  `apps/cuentas/permisos.py`.
- **S2:** `handler404` y `handler500` (`apps/cuentas/errores.py`, registrados en `config/urls.py`): bajo
  `/api` responden `{"error": "no_encontrado" | "error_interno", "mensaje": ...}`; fuera de `/api`, la
  respuesta normal de Django. El 500 no incluye traza ni datos. Pruebas: `apps/cuentas/tests/test_errores.py`
  (`docker compose exec app python manage.py test apps`, 4 pruebas, sin base de datos).
- **S1:** Django se conecta con `DATABASE_URL` (`mandale_app`); los scripts de arranque usan
  `DATABASE_ADMIN_URL`. El `entrypoint.sh` quita `DATABASE_ADMIN_URL`, `POSTGRES_APP_PASSWORD` y
  `POSTGRES_LECTURA_PASSWORD` del entorno antes de arrancar Gunicorn.
- **D7:** `preferencia.actualizado_en` lo pone un trigger de la base; no hace falta escribirlo en el PATCH.

- **D2/D11:** no hay `POST /api/demo/reiniciar` ni `DEMO_HABILITADA`; la demo se reinicia con
  `db/herramientas/reiniciar_demo.sh`.
- **D3:** `GET /api/me/movimientos` solo `completada`; `GET /api/envios?estado=pausada` (§7.10), PWA o bot
  vinculado, con el nivel de la evaluación más reciente. La PWA lo muestra como aviso en el inicio.
- **D4:** al confirmar el token se desactiva el vínculo activo del chat y el de la persona, en la misma transacción.

## Contrato implementado

- §2 autenticación: JWT con refresh solo en la cookie `__Host-mandale_refresh`, `X-Requested-With: mandale-pwa`,
  límite `auth` 5/min, `token_expirado` y `sesion_expirada`. El bot: `X-Service-Key` + `X-Chat-Id` vinculado
  (403 `no_vinculado`).
- §2.1 `cargar_semilla`: crea el usuario de Django de Valeria con `DEMO_PASSWORD` (mínimo 12) y llena
  `usuario.auth_user_id`.
- §4 a §9: catálogos, gestión, destinatarios, envíos (cotizar, evaluar, propósito, confirmar, esperar, parcial,
  cancelar, detalle y pausados), Telegram e IA. `POST /api/ia/interpretar` también lo usa la PWA (chat del asistente).
- IA con Gemini (`GEMINI_MODEL` y cadena `GEMINI_MODELOS_RESPALDO`) y respaldo local; el LLM no calcula cifras.
- Integraciones externas en `apps/proveedor/integraciones/` (CriptoYa, ExchangeRate-API, DolarApi, TRM, BrasilAPI,
  Nager.Date), con `INTEGRACIONES_OFFLINE=true` para las pruebas.

## Pendiente

- **D6:** las operaciones y los asientos se crean con el ORM (`apps/envios/servicios.py`,
  `apps/operaciones/servicios.py`), no con `fn_registrar_operacion`. La idempotencia ya cumple las reglas de D6
  (misma clave y datos → la misma operación; otros datos → `409 clave_repetida_otros_datos`), pero falta pasar
  a la función y el reintento único ante `UniqueViolation`.
- Pruebas del backend: corren como `mandale_admin` porque Django crea la base de prueba (ver README).

## Crédito (fase C1)

Implementado en `apps/credito` (contrato §13). Queda pendiente:

- **Arrepentimiento en días corridos** para todos los países. En CO la referencia dice "5 días hábiles"; falta una columna (o regla) que diga si el plazo es hábil o corrido.
- **Fricción de riesgo al aceptar** (dispositivo nuevo, cuenta tomada) y **R12**: van en la fase C4, con el motor de riesgo.
- **Mora y punitorio sin cierre diario**: las cuotas se marcan `vencida` al consultar o pagar, y el punitorio se calcula a la fecha del pago. El débito automático se guarda, pero lo ejecutará `cerrar_dia` (fase C5).
- **Cuotas de un crédito arrepentido**: quedan en `pendiente`, porque la app no puede borrar cuotas. Cualquier consulta de cuotas tiene que filtrar por `credito.estado` en `vigente` o `en_mora`.
- **Adelanto**: el interés de la cuota siguiente se recalcula sobre el saldo nuevo por el período completo, sin prorratear los días previos al adelanto.

## Inversiones (fase C2)

Implementado en `apps/inversiones` (contrato §14) y en el comando `publicar_valores_cuota`. Queda pendiente:

- **Ajuste por honorarios**: el valor cuota sigue la mediana de la categoría, que ya trae los honorarios típicos. Falta ajustarlo por la diferencia con los honorarios de los fondos de Mándale (plan §6.3).
- **ArgentinaDatos publica con atraso**: si el día no tiene datos de al menos 20 fondos, se usa el último día que sí los tiene. Si no hay datos nuevos desde el valor anterior, se usa el modelo. Así, a veces la variación de varios días cae en uno solo.
- **Rescate por monto**: se pasa a cuotapartes con el último valor publicado, así que el monto final puede diferir un poco. La idempotencia de un rescate por monto no compara el monto.
- **Sin cancelación de órdenes**: el estado `cancelada` existe en el modelo, pero el contrato no tiene endpoint para cancelar.
- **Impuesto sobre la ganancia**: 0 % en el MVP. Falta el parámetro por país (plan §6.2).
- **Procesamiento perezoso**: hasta el cierre diario de C5, las órdenes se conciertan y liquidan al consultar o con `publicar_valores_cuota`.

## IA, bot y riesgo (fase C4)

- **R12** (`reglas-v2`): un envío a un destinatario nuevo dentro de las 24 h de un desembolso suma 25 puntos. `horas_desde_desembolso` queda en `perfil_snapshot`. Las evaluaciones anteriores conservan `reglas-v1`.
- **Asistente (§9.4)**:
  - Nuevas herramientas de consulta (§9.1): `credito_perfil`, `simular_credito`, `mis_creditos`, `fondos` y `mis_inversiones`.
  - Nueva acción `inversion` (borrador validado) y nuevas pantallas `credito` e `inversiones`.
  - El contexto suma estados sin cifras; los datos de los fondos salen de la tabla `fondo`.
- **Avisos**: `rescate_disponible` se manda al liquidar un rescate. `cuota_por_vencer` está implementado, pero lo dispara el cierre diario de la fase C5.
- **Pendiente**: la fricción del motor de riesgo al **aceptar** un crédito (dispositivo nuevo, cuenta tomada) todavía no está. R12 protege el paso siguiente: sacar la plata con un envío.
- La PWA precarga Crédito (`?monto=&plazo=`) e Inversiones (`?fondo=&tipo=&monto=`) desde los botones del chat, aunque la persona ya esté en esa pantalla.

## Cierre diario y reloj de la demo (fase C5)

- **`cerrar_dia`** (`apps/credito/cierre.py`), idempotente. En orden:
  1. Valor cuota y órdenes de fondos.
  2. Débitos automáticos, de la cuota más antigua a la más nueva. Si no hay saldo para la más antigua, no se paga una más nueva.
  3. Mora, con el punitorio registrado en `cuota.punitorio`.
  4. Ofertas vencidas.
  5. Recordatorios `cuota_por_vencer`, uno por cuota.
- **Servicio `scheduler`**: lo corre cada hora.
- **Reloj de la demo**: `RELOJ_DEMO` (`apps/operaciones/reloj.py`) corre `timezone.now()` en toda la app. Los valores por defecto de los modelos y `now()` de PostgreSQL siguen con la hora real, así que `creado_en` y `actualizado_en` muestran cuándo se escribió la fila, no la fecha de la demo.
- **Pendiente**: un débito automático sin saldo solo queda en el log. Falta avisarle a la persona por Telegram, con un tipo de notificación nuevo que hay que documentar primero (D8).
- **Pendiente**: el contenedor `scheduler` usa el `entrypoint.sh` de `app`, que también aplica los scripts de la base al arrancar. Es idempotente, pero repite el trabajo de `app`.
- **Pendiente**: avanzar el reloj deja en la base los valores cuota y los estados de esas fechas. Para volver atrás hay que restaurar la semilla con `db/herramientas/reiniciar_demo.sh`.
