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
## Fase 1 del plan de ajustes (backend/PLAN.md §6)

### Paso 1.1: cifras de la §12 y pruebas de A1 y A2 (28-11-2026)

`apps/gestion/tests/test_cifras_valeria.py`. Montos comparados con `Decimal` (`json.loads(parse_float=Decimal)`).
Suite completa: 54 pruebas, **51 pasan y 3 fallan** (las de A1 y A2, como se esperaba).

| Prueba | Resultado | Causa |
|---|---|---|
| `test_saldo` (USD 1941.5 · ARS 1629400 · 3105.36) | ✅ Pasa | — |
| `test_resumen_noviembre` (2400/2 · 400/2 · 610/9 · 1.0) | ✅ Pasa | — |
| `test_por_destinatario_mama` (2200 · 11 · 5.5) | ✅ Pasa | — |
| `test_gasto_por_categoria_noviembre` (1010 y sus 5 categorías) | ✅ Pasa | — |
| `test_rendimiento` (500 · 574000 · 700000 · +21.95 %) | ✅ Pasa | — |
| `test_alertas` (Música streaming, 11.99 × 2) | ✅ Pasa | — |
| `test_a1_cotizar_no_registra_la_tasa_en_vivo_en_tasa_cambio` | ❌ Falla (2921 ≠ 2920) | `proveedor/tasas.py::_registrar` inserta la tasa en vivo de BOB (ExchangeRate-API) en `mandale.tasa_cambio` al cotizar a Mamá |
| `test_a1_cotizar_en_pesos_no_cambia_saldo_ni_rendimiento` | ❌ Falla (total 2877.94 ≠ 3105.36) | Con el reloj en diciembre, la tasa ARS en vivo (~1.745) queda como la última fila y `v_tasa_vigente` (D1) la toma para el saldo y el rendimiento |
| `test_a2_resumen_sin_mes_en_diciembre_devuelve_noviembre` | ❌ Falla (`2026-12`, todo en 0) | `gestion/views.py::mes_param` usa el mes del calendario cuando falta `mes` |

**Lo que encontré al investigar A1** (precisa la descripción de `PLAN.md` §2):
- Cotizar a **Mamá** (BOB) no cambia las cifras de la §12: solo guarda una fila de BOB, y Valeria no tiene cuenta en BOB.
  Por eso la primera prueba de A1 mira `tasa_cambio` y no el saldo.
- El saldo y el rendimiento cambian solo cuando se cotiza a un destinatario en **ARS** y la fila en vivo queda
  **después** del último punto de la serie (30-11-2026). Hoy (28-11) la fila nueva queda antes del 30-11 y
  `v_tasa_vigente` sigue en 1400; desde el 1-12 cualquier cotización en ARS rompe el 3105.36 y el +21.95 %. Por eso la
  segunda prueba fija el reloj en el 5-12-2026.
- `apps/proveedor/tests.py::test_tasa_en_vivo_se_registra_en_tasa_cambio` verifica hoy lo contrario de A1. En el
  paso 1.2 hay que cambiarla para que verifique que la tasa en vivo **no** se guarda.
- El mercado se simula parcheando `apps.proveedor.integraciones.mercado.obtener_json`. El resto de las
  integraciones sigue con `INTEGRACIONES_OFFLINE=True`, así que no se llama a internet.

### Paso 1.2: A1 resuelto, tasas de la demo deterministas (29-11-2026)

- `apps/proveedor/tasas.py`: las tasas en vivo **ya no se escriben** en `mandale.tasa_cambio` (se borró `_registrar`);
  quedan solo en la caché del proveedor. La tasa de la base es la última de la serie, sin `vigente_desde <= ahora`
  (D1, misma regla que `v_tasa_vigente`).
- Nueva variable `TASAS_EN_VIVO` (por defecto `false`, en `settings.py` y `infra/env/app.env.example`):
  - con `false`, la cotización usa la tasa de la base y no consulta el mercado;
  - con `true`, usa CriptoYa → ExchangeRate-API → base, y lo indica en `fuente_tasa` sin guardarla.
- Márgenes sin cambios (`SPREAD_SIN_MERCADO`, `MARGEN`): van en M2 de `docs/PLAN_MULTIMONEDA.md`.

| Prueba | Antes | Ahora |
|---|---|---|
| `gestion`: `test_a1_cotizar_no_registra_la_tasa_en_vivo_en_tasa_cambio` | ❌ | ✅ |
| `gestion`: `test_a1_cotizar_en_pesos_no_cambia_saldo_ni_rendimiento` | ❌ | ✅ |
| `proveedor`: `test_tasa_en_vivo_se_registra_en_tasa_cambio` → `test_tasa_en_vivo_no_se_guarda_en_tasa_cambio` | exigía guardar | ✅ exige no guardar |
| `proveedor`: `test_sin_tasas_en_vivo_usa_la_ultima_de_la_base` (nueva: sin red y ARS 1400) | — | ✅ |
| `gestion`: `test_a2_resumen_sin_mes_en_diciembre_devuelve_noviembre` | ❌ | ❌ (paso 1.3) |

- Las dos pruebas de A1 ahora llevan `@override_settings(TASAS_EN_VIVO=True)`: el caso que protegen es cotizar con el
  mercado en vivo. `test_si_criptoya_cae_usa_referencia` y `test_sin_red_usa_la_tasa_vigente_de_la_base` también,
  porque prueban la cadena en vivo.
- Suite: backend 59 pruebas, 58 pasan y 1 falla (A2, esperado); `db/` 186 en verde.

### Paso 1.3: A2 resuelto, mes por defecto = último mes con movimientos (29-11-2026)

- `db/consultas/consultas.sql`: consulta nueva `ultimo_mes_con_movimientos` (primer día del mes, en UTC, de la
  operación completada más reciente; `NULL` si no hay). Sin cambios en tablas, columnas ni vistas.
- `apps/gestion/views.py::mes_param(request, usuario_id)`: sin `mes`, usa esa consulta; si es `NULL`, el mes actual.
  Con `mes` explícito, igual que antes. Aplica a `resumen` y `gasto-por-categoria`. `alertas` no usa `mes_param`
  (devuelve todos los meses): sin cambios.
- Contrato §5.2 (y una línea en §5.4): "por defecto, el último mes con movimientos de la persona".
- Pruebas nuevas en `db/tests/test_vistas.py`: Valeria → 2026-11-01; sin operaciones completadas → `NULL`; las
  pendientes no cuentan y el mes es el de UTC (1-12 02:00 UTC → diciembre).

| Prueba | Antes | Ahora |
|---|---|---|
| `gestion`: `test_a2_resumen_sin_mes_en_diciembre_devuelve_noviembre` | ❌ (`2026-12`, todo en 0) | ✅ |

- Suite: backend 59 de 59 en verde; `db/` 189 (186 + 3 nuevas) en verde. **Las 9 pruebas de la §12 y de A1/A2 pasan.**

### Paso 1.4: A3, límites por IP real (29-11-2026). Backend resuelto; **despliegue con túnel pendiente**

- `config/settings.py`: `REST_FRAMEWORK["NUM_PROXIES"] = 1`. La IP del límite es la última de `X-Forwarded-For`
  (la que agrega Caddy).
- Pruebas nuevas en `apps/cuentas/tests/test_limites.py`:

| Prueba | Antes | Ahora |
|---|---|---|
| `test_misma_ip_sexto_intento_429` | ✅ | ✅ |
| `test_ip_distinta_no_comparte_el_limite` | ✅ | ✅ |
| `test_ip_falsificada_por_el_cliente_no_evade_el_limite` | ❌ (seis 401) | ✅ (el sexto, 429) |

- **Lo que encontré: la descripción de A3 en `PLAN.md` no era exacta.** Sin `NUM_PROXIES`, DRF no usa la IP de Caddy:
  usa el `X-Forwarded-For` **completo** como identificador. Dos IP distintas ya no compartían el límite. El problema
  real era otro: un cliente que antepone una IP inventada cambia el identificador y evade el límite. Eso es lo que
  corrige `NUM_PROXIES = 1`.
- **Caddy (`infra/Caddyfile`, v2.11.9):** `reverse_proxy` sí envía `X-Forwarded-For`, pero como no tiene
  `trusted_proxies`, **descarta el que trae el cliente** y pone la IP de quien se conecta a él. Verificado en local:
  6 logins con 6 `X-Forwarded-For` falsos distintos → el sexto, 429.

**Bloqueo (pregunta abierta).** En el despliegue del hackatón (`infra/DESPLIEGUE_HACKATON.md`: Cloudflare → `cloudflared`
→ Caddy), quien se conecta a Caddy es `cloudflared`. Entonces `X-Forwarded-For` trae siempre la IP de `cloudflared` y
**todas las personas comparten el mismo contador**: 5 intentos fallidos de cualquiera bloquean el login de todos por un
minuto. `NUM_PROXIES = 1` no lo cambia (no empeora ni mejora ese caso). Arreglarlo es un cambio de `infra/`. ¿Cuál
se aplica?
  - **(a)** En el Caddyfile, `reverse_proxy app:8000 { header_up X-Forwarded-For {http.request.header.CF-Connecting-IP} }`.
    Es simple, pero solo es seguro si Caddy **no** se puede alcanzar sin pasar por el túnel. Hoy el puerto se publica en
    `localhost:8090`, así que alguien en la misma red no podría falsificarlo, pero hay que confirmarlo.
  - **(b)** Opción global `servers { trusted_proxies static private_ranges; client_ip_headers CF-Connecting-IP }`. Caddy
    confía en `cloudflared` (red privada) y toma la IP real; habría que revisar el `NUM_PROXIES` resultante con una prueba.
  - **(c)** Aceptarlo para la demo (pocas personas) y subir el límite de `auth`.

## M2 de docs/PLAN_MULTIMONEDA.md: tasa cruzada con un solo margen (29-11-2026)

- `apps/envios/dominio/cotizacion.py`: `cotizar(..., tasa_origen, tasa_destino, moneda_origen="USD")` aplica la sección 3
  del plan. Un solo margen, `MARGEN_CAMBIO = 0.015`, solo si las monedas difieren. `monto_destino` se calcula con la tasa
  sin redondear y `tasa` (6 decimales) queda solo como referencia. Las rutas traen `comision_origen`, `debito_origen` y
  `costo_total_usd`; la cotización trae `monto_origen`, `tasa_mercado`, `tasa_aplicada` y `cambio_usd` (2 decimales,
  mitad hacia arriba).
- **Fin del doble margen:** se borraron `MARGEN` (0,5 %) de `cotizacion.py` y `SPREAD_SIN_MERCADO` (1 %) de
  `apps/proveedor/tasas.py`; `Tasa.conversion` ya no lleva margen. La cotización usa `tasa.referencia` (la de la base,
  o la de mercado con `TASAS_EN_VIVO=true`).
- `apps/envios/servicios.py::cotizacion` llama con origen USD (`tasa_origen = 1`): cotizar, evaluar y confirmar funcionan
  igual. M3 agrega `moneda_origen` a los servicios y a la API.
- **Única cifra que cambia:** 200 USD a Mamá llegan como 1371,12 BOB (antes 1371,19). Verificado en la API real (tasa
  6,8556). Ninguna prueba existente tenía 1371,19 ni 1392.
- **Decimales por moneda:** se toman de `dominio/paises.py` (COP y CLP sin decimales). Ojo: en `mandale.moneda` COP
  tiene 2 decimales (`ml/data/semilla/moneda.csv`). **Resuelto (29-11-2026): COP va en pesos enteros (0 decimales)**;
  `mandale.moneda`, la semilla y el generador se corrigieron (ver `db/PENDIENTES.md`).
- Pruebas: las 2 de cotización anteriores (con la API vieja) se reemplazaron por 10 en
  `apps/envios/tests/test_dominio.py`:
  - los 4 casos de referencia;
  - la tasa sin redondear (979,37 y no 979,40);
  - el modo `recibe` hacia arriba (ARS 204212,62; COP 583465);
  - COP y CLP sin decimales;
  - el costo por ruta (3,50 y 7,00);
  - 0,045 → 0,05;
  - la referencia del banco (21).

  `proveedor/tests.py`: `conversion` sin el 0,99.
- Suite: backend 70 de 70; `db/` 194 de 194.

## M3 de docs/PLAN_MULTIMONEDA.md: flujo del envío desde cualquier cuenta (29-11-2026)

- **Cuentas (ajustado después de M3):** los envíos usan `Usuario.cuenta_existente(moneda)`, que solo busca y, si no
  existe, responde `400 datos_invalidos` ("No tienes cuenta en BOB") sin crearla. `Usuario.cuenta(moneda)` sigue
  creando la cuenta si falta, porque crédito e inversiones (`apps/credito/`, `apps/inversiones/`, de otro compañero)
  la usan para acreditar. **Desvío del plan:** M3 pedía que `cuenta()` dejara de crear; se dejó así para no romper esos
  módulos. La recarga dentro de un envío busca la cuenta local sin crearla.
- **Cotizar:** acepta `moneda_origen` (por defecto USD). Valida la cuenta y usa las tasas de la base. Devuelve los campos
  de §7.2: `moneda_origen`, `monto_origen`, `tasa_mercado`, `tasa_aplicada`, `costo_total_usd` con su desglose, por ruta
  `comision_origen`, `debito_origen` y `costo_total_usd`, y `saldo_origen`. Sin USD de origen, `recarga.necesaria`
  es `false` (DM1).
- **Evaluar:** `moneda_origen` y `monto_origen` opcionales. Si llega solo `monto_usd`, el origen es USD como antes.
  - La operación guarda `moneda_origen`, `monto_origen` y `monto_usd` (6 decimales); el motor de riesgo recibe `monto_usd`.
  - La solicitud comparada para la idempotencia agrega `moneda_origen` y `monto_origen` **solo si el origen no es USD**.
    Así los envíos en USD, y los pendientes que ya existían, se comparan igual que antes.
- **Decisión: dónde se guarda la comisión en la moneda de origen.** La operación no tiene columna para eso y no se
  cambian tablas. Se guarda en `perfil_snapshot` de la primera evaluación (`tasa_origen`, `tasa_destino`,
  `comision_origen`). Así el débito al confirmar es el cotizado, aunque la tasa cambie. Un parcial usa los datos de la
  operación original.
- **Confirmar:** debita solo la cuenta de `moneda_origen` por `monto_origen + comision_origen`. Si no alcanza:
  `409 saldo_insuficiente` con `detalles.faltan`, `detalles.moneda` y `detalles.faltan_usd` (este último hacia arriba).
  Con USD también trae `faltan` y `moneda`. Recarga solo con origen USD.
- **Parcial:** la parte hereda `moneda_origen`. El límite se compara en USD y la parte se cobra en la moneda de origen
  (100 USD = 140000 ARS). **A13 resuelto:** la comisión se cobra una sola vez, en la parte enviada primero; el resto
  queda con `comision_usd = 0`. Esto también cambia el parcial en USD.
- **Respuestas:** `detalle` (7.3, 7.9) y `confirmar` (7.5) agregan `moneda_origen`, `monto_origen`, `debito_origen` y
  `costo_total_usd`. El parcial (7.7) agrega `moneda_origen` y `monto_origen` en `parcial` y `resto`.
- **Pendiente:** `saldos` en confirmar sigue trayendo todas las cuentas. El contrato dice "las cuentas que cambiaron";
  todas es un superconjunto y la PWA ya lo usa así.
- **Pruebas:** `MultimonedaTest` en `apps/envios/tests/test_flujos.py`, 6 pruebas:
  - cotizar desde ARS;
  - ARS → BOB de punta a punta (débito exacto de 200700 ARS, USD sin cambios, confirmar dos veces sin duplicar
    asientos, y movimientos en ARS);
  - saldo insuficiente en ARS (faltan 300 ARS ≈ 0,22 USD, sin recarga);
  - parcial desde ARS con una sola comisión;
  - sin `moneda_origen`, como hoy;
  - una moneda sin cuenta responde 400 y no crea cuentas.

  Suite: backend 76 de 76; `db/` 196 de 196; `verificar.py` 6 de 6.

### Ajustes pendientes de M3 (29-11-2026)

- Prueba nueva `test_riesgo_medio_proposito_y_confirmar_desde_ars`: 200000 ARS a Mamá con "urgente" y 3 cambios de
  pestaña → nivel medio → `falta_proposito` → propósito → confirmar. El débito sigue siendo exactamente 200700 ARS y
  el USD no cambia.
- Contrato §7.5: "`saldos`: todas las cuentas de la persona después del envío" (era "las cuentas que cambiaron").
- `cuenta_existente()` en lugar de cambiar `cuenta()` (ver arriba): la prueba de crédito de Rosa fallaba con
  "No tienes cuenta en USD".
- Suite: backend 124 de 124 (incluye crédito e inversiones); `db/` 214 de 214.

## Mejoras anotadas (no bloquean)

- **Ahorro frente al banco en envíos de la semilla:** hoy resta solo la comisión; para unificar la regla, calcular el
  cambio como `monto_usd × 1,5 %`. Mejora, no bloquea.

## M7a de docs/PLAN_MULTIMONEDA.md: convertir entre mis cuentas (29-11-2026)

- **Contrato §7.11** (commit aparte `39db203`): `POST /api/conversiones/cotizar` y `POST /api/conversiones`, solo PWA
  (§2.4). La recarga con margen está en §7.2 y §7.5. DM5 y DM6 están en `docs/DECISIONES.md`.
- **Dominio** (`dominio/cotizacion.py`):
  - `tasa_cruzada()` es el único lugar del margen (DM4); la usan `cotizar` (envíos, M2) y `convertir`.
  - `convertir()` calcula sin comisión fija: el costo es solo `cambio_usd`. El mínimo (DM6) es 1 USD en la moneda de
    origen, redondeado hacia arriba.
- **Servicio** (`apps/envios/conversiones.py`):
  - Valida monedas del catálogo, distintas entre sí, y que la cuenta de origen exista (`cuenta_existente`: 400 sin
    crear filas).
  - Bloquea al usuario, aplica la idempotencia (misma clave: mismos `desde`, `hacia` y `monto`) y revisa el saldo
    (`409` con `faltan`, `moneda` y `faltan_usd`).
  - Crea la operación `conversion` (categoría `conversiones`, comisión 0) con dos asientos por
    `apps/operaciones/servicios.asentar`. La cuenta de destino se crea si no existe (`Usuario.cuenta`).
- **Recarga con margen (DM5):** `plan_recarga` calcula `monto_local = falta × tasa / 0,985`, hacia arriba. 59 USD
  cuestan 83857,87 ARS (antes 82600). La §12 no cambia.
- **`tasa_aplicada`, una sola convención (resuelto el 29-11-2026):** unidades de destino por 1 de origen, como en el
  contrato. La recarga dentro de un envío ahora guarda ARS → USD = 0,000704 (antes 1400). Las conversiones de la
  semilla quedan con la inversa (pesos por dólar), anotado en `docs/modelo_datos.md`; ningún cálculo usa el campo.
- **Pruebas** (`apps/envios/tests/test_conversiones.py`, 16):
  - los 4 casos de referencia, en el dominio y por la API (5000 COP → 1723,75 ARS; 140000 ARS → 98,50 USD;
    100 USD → 137900 ARS; 3000 COP → 400 con mínimo 4000 COP);
  - saldo insuficiente; misma moneda; moneda sin cuenta (sin crear filas); cuenta de destino creada (ARS → PEN 36,45);
  - idempotencia (una sola operación; otros datos → 409);
  - rendimiento después de 140000 ARS → USD (guardado 598,5; pesos 714000);
  - recarga de un envío con margen; el bot recibe 403.
- Suite: backend 142 de 142 (con crédito, inversiones y las 9 de la §12); `db/` 214; frontend 24; `verificar.py` 6/6.
