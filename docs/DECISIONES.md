# Mándale: decisiones resueltas

> Fecha: 28-11-2026. Resuelve las decisiones D1 a D13, los hallazgos de seguridad y las correcciones de
> `docs/OBSERVACIONES_Y_PENDIENTES.md`. Ubicación sugerida: `docs/DECISIONES.md`.
> Cuando una decisión de este documento contradiga un plan, manda este documento hasta que el plan se actualice.

## Resumen

| # | Tema | Decisión | Quién | Cambia código |
|---|---|---|---|---|
| D1 | Tasa vigente | La última de la serie, sin filtrar por fecha | Docs | No (ya está así) |
| D2 | Reinicio de la demo | Restaurar un respaldo con un script. Se elimina `POST /api/demo/reiniciar` | Base y docs | Sí: script nuevo |
| D3 | Movimientos visibles | Solo `completada`. Endpoint nuevo `GET /api/envios?estado=pausada` | Docs y backend | Sí: backend |
| D4 | Vínculos de Telegram | Uno activo por persona | Base y backend | Sí: índice |
| D5 | Evaluaciones por operación | Varias; vale la más reciente | Docs | No |
| D6 | `fn_registrar_operacion` | Se acepta la firma actual | Backend | No |
| D7 | Fechas de auditoría | `preferencia` gana `creado_en` y `actualizado_en`; el resto se aclara en el modelo | Base y docs | Sí: columnas |
| D8 | `notificacion.tipo` | Cerrado con `CHECK` | — | No |
| D9 | `DELETE` para `mandale_app` | No se da en ninguna tabla | — | No |
| D10 | `EsBot` duplicado | Se borra `apps/telegram/permisos.py` | Backend | Sí |
| D11 | `DEMO_HABILITADA` | Desaparece (consecuencia de D2) | Docs | No |
| D12 | Estructura del bot | Paquete `bot/bot/` | Docs | No (ya está así) |
| D13 | Python del bot | 3.12 | Docs | No |
| S1 | Variables de entorno | Un archivo por servicio | Infra | Sí |
| S2 | Errores bajo `/api` | 404 y 500 en JSON | Backend | Sí |
| DM1–DM6 | Envíos desde cualquier moneda y conversiones | Ver §5 | Backend | Sí (`docs/PLAN_MULTIMONEDA.md`) |

---

## 1. Decisiones

### D1. Tasa vigente: la última de la serie

**Decisión.** `v_tasa_vigente` toma la tasa más reciente de cada par, sin compararla con la fecha actual.
Es lo que ya hace `db/sql/070_vistas.sql`.

**Por qué.** Con datos simulados, las cifras de la demo no deben depender del día en que se presente. Así se
mantienen los 3.105,36 USD de saldo total y el +21,95 % de rendimiento del contrato.

**Consecuencias.**
- Ninguna lógica del backend busca la tasa "de hoy" con `vigente_desde <= now()`. Siempre usa `v_tasa_vigente`.
- La serie termina el 30-11-2026. Después de esa fecha las cifras no cambian, que es lo buscado.
- Con tasas reales (fuera del MVP) se filtra por fecha. Se anota como límite conocido.

**Cambios en documentos.**
- `docs/contratos_api.md` §1 (convenciones): agregar "La tasa vigente es la última registrada para cada par,
  sin importar la fecha. Con datos simulados, las cifras no cambian según el día".
- `docs/modelo_datos.md`, en la descripción de `tasa_cambio`: la misma regla.

### D2. Reinicio de la demo: restaurar un respaldo

**Decisión.** La demo se reinicia restaurando un respaldo tomado justo después de cargar la semilla. Lo hace un
script de administración que se ejecuta en el servidor. **No hay endpoint para reiniciar.**

**Por qué.**
- Un endpoint que reescribe el libro mayor contradice la regla de que los asientos no se editan ni se borran, y
  abre una superficie de ataque que no hace falta.
- Los asientos inversos (opción a) dejan las operaciones de la prueba anterior en los movimientos de Valeria.
- Desactivar el trigger (opción b) es la opción más riesgosa.
- Un respaldo deja todo coherente (saldos, versiones, tokens, `auth_user`) y se restaura en segundos.

**Implementación (base de datos).**
1. `db/herramientas/respaldar.sh` ya existe. Se agrega el respaldo de referencia `respaldos/semilla.dump`,
   tomado una vez con la base recién cargada.
2. Script nuevo `db/herramientas/reiniciar_demo.sh`:
   1. Detiene `app` y `bot` (`docker compose stop app bot`).
   2. Restaura `respaldos/semilla.dump` como `mandale_admin` (`pg_restore --clean --if-exists`).
   3. Arranca `app` y `bot`. El arranque normal (`migrate` → `crear_bd.py` → `cargar_semilla`) es repetible y
      no cambia los datos restaurados.
   4. Imprime el resultado de `verificar.py`.
3. Prueba: después de hacer un envío, `reiniciar_demo.sh` devuelve las cifras de la §12 del contrato.
4. `respaldos/` y `*.dump` siguen fuera del repositorio (contienen hashes de contraseñas).

**Cambios en documentos.**
- `docs/contratos_api.md`: eliminar §10 (`POST /api/demo/reiniciar`), su fila en la tabla de acceso (§2.4) y en
  responsabilidades (§11). Agregar en §11: "El reinicio de la demo es una tarea de administración
  (`db/herramientas/reiniciar_demo.sh`), no un endpoint".
- `bot/PLAN.md` y la PWA: si mencionan un botón o comando de reinicio, se quita.
- `db/PLAN.md`: agregar el script al Hito 11 (sección 4 de este documento).

### D3. Movimientos visibles: solo completadas

**Decisión.** `GET /api/movimientos` y `v_movimiento` muestran solo operaciones `completada`. Los envíos en
pausa se consultan con un endpoint aparte, y la PWA los muestra como aviso en el inicio ("Tienes un envío en
pausa").

**Por qué.** Movimientos refleja el libro mayor: solo lo que movió dinero. Un envío en pausa es algo por
decidir, no un movimiento.

**Endpoint nuevo (se agrega al contrato §7).**

```
GET /api/envios?estado=pausada
Autenticación: JWT de la persona (PWA) o clave de servicio + X-Chat-Id (bot).
200:
{
  "resultados": [
    {
      "id": "uuid",
      "destinatario": {"id": "uuid", "alias": "Carlos"},
      "monto_origen": 300.00,
      "moneda_origen": "USD",
      "nivel": "alto",
      "disponible_desde": "2026-11-28T19:45:00Z",
      "creado_en": "2026-11-28T19:30:00Z"
    }
  ]
}
```

- Solo se admite `estado=pausada` en el MVP. Otro valor responde `400 parametro_invalido` (o el código de
  validación que ya use el contrato §3).
- Orden: `creado_en` descendente. Sin paginación (una persona tiene pocos envíos en pausa).
- Usa el índice de operaciones pausadas que ya existe.

**Cambios en documentos.** `docs/contratos_api.md` §5.3 (aclarar "solo completadas") y §7 (endpoint nuevo).
`bot/PLAN.md`: el comando de movimientos no muestra pausas.

### D4. Vínculos de Telegram: uno activo por persona

**Decisión.** Cada persona tiene como máximo un chat de Telegram activo. Al vincular un chat nuevo, el backend
desactiva el anterior en la misma transacción.

**Por qué.** Los avisos van a un solo lugar y una persona no puede quedar expuesta en un chat que olvidó.

**Implementación.**
- Base: índice único parcial por `usuario_id` entre vínculos activos, con la misma condición que ya usa el
  índice de chat único. Prueba nueva: un segundo vínculo activo para la misma persona falla.
- Backend: al confirmar el token de vinculación, primero desactiva el vínculo activo de esa persona y después
  crea el nuevo.

**Cambios en documentos.** `docs/modelo_datos.md` (restricción nueva en la tabla de vínculos) y
`docs/contratos_api.md` §8 ("Vincular un chat nuevo desactiva el anterior").

### D5. Evaluaciones por operación: varias

**Decisión.** Una operación puede tener varias evaluaciones de riesgo (por ejemplo, al reevaluar con el
propósito). La que vale es la más reciente (`creado_en` mayor). Las anteriores se conservan como historial.

**Cambios en documentos.** `docs/modelo_datos.md` §2: `OPERACION ||--o{ EVALUACION_RIESGO`, y la nota "vale la
más reciente". Ya existe el índice de última evaluación.

### D6. Firma de `fn_registrar_operacion`: se acepta

**Decisión.** Se mantiene `fn_registrar_operacion(p_operacion jsonb, p_asientos jsonb)`. Dos llamadas son "la
misma operación" si coinciden `clave_idempotencia` y estos datos: `tipo`, `monto_origen`, `moneda_origen`,
`destinatario_id` y `comercio_id`.

**Reglas para el backend.**
- Misma clave y mismos datos: devuelve la operación existente (respuesta idempotente).
- Misma clave y otros datos: `409 clave_repetida_otros_datos`.
- Si dos llamadas con la misma clave llegan a la vez y una recibe `UniqueViolation` (23505), el backend reintenta
  una vez; en el reintento obtiene la operación existente.
- Los asientos se crean **solo** con esta función. Nunca `INSERT ... ON CONFLICT` sobre `asiento` (el trigger
  suma el saldo antes de detectar el duplicado).

**Cambios en documentos.** `docs/contratos_api.md` §1 (idempotencia): listar los cinco datos.

### D7. Fechas de auditoría

**Decisión.**

| Grupo | Tablas | Columnas |
|---|---|---|
| Se editan | `usuario`, `cuenta`, `destinatario`, `operacion`, `preferencia` | `creado_en` y `actualizado_en` |
| Solo se insertan | `asiento`, `evaluacion_riesgo`, `reporte_fraude`, `notificacion`, `token_vinculacion` | `creado_en` |
| Catálogos y referencia | `pais`, `moneda`, `categoria`, `comercio`, `tasa_cambio` | Ninguna (la tasa usa `vigente_desde`) |
| Fechas propias | `dispositivo`, vínculo de Telegram | Las de su propio dato (primera y última vez, vinculado y desvinculado) |

- **Cambio en la base:** `preferencia` gana `creado_en` y `actualizado_en` (`TIMESTAMPTZ NOT NULL DEFAULT
  now()`), con `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` para que `crear_bd.py` siga siendo repetible.
- El backend actualiza `actualizado_en` en cada `PATCH /api/preferencias`.
- Las columnas de más que encontró la revisión (`creado_en`/`actualizado_en` en `usuario`, `cuenta`,
  `destinatario` y `operacion`, y `creado_en` en `token_vinculacion`) **se aceptan**: el modelo se actualiza
  para incluirlas.

**Cambios en documentos.** `docs/modelo_datos.md` §3.4 y §3.5: la tabla anterior y `JSON` → `JSONB`.

### D8. `notificacion.tipo`: cerrado

**Decisión.** Se mantienen `envio_entregado`, `cobro_duplicado` y `pausa_lista` con `CHECK`. Un tipo nuevo se
agrega primero al modelo y después al `CHECK`.

**Actualización (fase C4).** Se agregaron `cuota_por_vencer` y `rescate_disponible`, primero en `docs/modelo_datos.md`
§3.5 y después en el `CHECK` (`db/sql/057_inversiones.sql`).

### D9. Sin `DELETE` para `mandale_app`

**Decisión.** `mandale_app` no tiene `DELETE` en ninguna tabla. Los tokens de vinculación vencidos o usados se
descartan por `usado_en` y `expira_en`, sin borrarlos. La blacklist de refresh de simplejwt vive en `public`
(tablas de Django) y no se afecta. Sin cambios.

### D10. `EsBot`: se elimina

**Decisión.** Se borra `backend/apps/telegram/permisos.py`. La autenticación del bot es solo `ClaveServicio`
(clave de servicio + `X-Chat-Id`). Las vistas del bot usan `IsAuthenticated` con esa autenticación. Se revisa
que ninguna vista ni prueba importe `EsBot`.

### D11. `DEMO_HABILITADA`: desaparece

**Decisión.** Como no hay endpoint de reinicio (D2), la variable no hace falta. Se quita del contrato y no se
agrega a `.env.example` ni a `CONTENEDORES.md`.

### D12. Estructura del bot: `bot/bot/`

**Decisión.** Se usa la estructura que ya tiene el repositorio y que describe `CONTENEDORES.md`:

```
bot/
  Dockerfile
  requirements.txt
  bot/
    __main__.py
    ...
  tests/
```

Las variables del bot van en `infra/env/bot.env` (ver S1), con su ejemplo en `infra/env/bot.env.example`.

**Cambios en documentos.** `bot/PLAN.md` §4.

### D13. Python del bot: 3.12

**Decisión.** 3.12, igual que `app`. **Cambios en documentos.** `bot/PLAN.md` §6.

---

## 2. Seguridad

### S1. Variables de entorno por servicio (antes de Lightsail)

**Decisión.** Se reemplaza el `env_file: .env` compartido por un archivo por servicio en `infra/env/`:

| Archivo | Servicio | Variables |
|---|---|---|
| `db.env` | `db` | `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_APP_PASSWORD`, `POSTGRES_LECTURA_PASSWORD` |
| `app.env` | `app` | `DATABASE_URL` (como `mandale_app`), `DATABASE_ADMIN_URL` (solo para `crear_bd.py` y `cargar_csv.py`), `JWT_SIGNING_KEY`, `DEMO_PASSWORD`, `SERVICE_KEY`, `GEMINI_API_KEY`, `DJANGO_*`, `POSTGRES_APP_PASSWORD`, `POSTGRES_LECTURA_PASSWORD` |
| `bot.env` | `bot` | `TELEGRAM_TOKEN`, `SERVICE_KEY`, `BOT_USERNAME`, `USE_MOCK`, `LOG_LEVEL` |

- `web` (Caddy) no recibe secretos; el dominio va como variable del compose.
- `SERVICE_KEY` está en `app.env` y `bot.env` con el mismo valor.
- En el repositorio solo van los ejemplos: `infra/env/*.env.example`. `.gitignore` agrega `infra/env/*.env` y
  mantiene permitido `!infra/env/*.env.example`.
- Si hoy `app` usa una sola `DATABASE_URL` de administrador, se separa en dos: Django en ejecución usa
  `mandale_app`; el entrypoint usa `DATABASE_ADMIN_URL` solo para los scripts de arranque. Si el nombre de la
  variable de administrador ya existe con otro nombre en el código, se conserva ese nombre.
- Prueba: `docker compose exec bot env` no muestra `POSTGRES_*`, `JWT_SIGNING_KEY`, `DEMO_PASSWORD` ni
  `GEMINI_API_KEY`.

**Cambios en documentos.** `infra/CONTENEDORES.md` §7 y §8, `.env.example` (se reemplaza por los tres ejemplos)
y `README.md` (cómo preparar las variables).

### S2. Errores 404 y 500 en JSON bajo `/api`

**Decisión.** `handler404` y `handler500` en `config/urls.py`. Bajo `/api` responden el formato del contrato §3:

```json
{"error": "no_encontrado", "mensaje": "El recurso no existe."}
{"error": "error_interno", "mensaje": "Ocurrió un error. Intenta de nuevo."}
```

- Fuera de `/api` (por ejemplo `/admin`) se mantiene la respuesta normal de Django.
- El 500 nunca incluye la traza, montos ni datos de la persona (con `DEBUG=False`).
- Si `no_encontrado` o `error_interno` no están en el catálogo del contrato §3, se agregan.
- Pruebas: `GET /api/no-existe` → 404 en JSON; una vista que lanza una excepción → 500 en JSON.

### S3. Respaldos

Sin cambios: `respaldos/` y `*.dump` siguen ignorados. Se guardan fuera del repositorio porque incluyen hashes
de contraseñas (`public.auth_user`). Aplica también a `semilla.dump` (D2).

---

## 3. Correcciones a los documentos

| Documento | Corrección | Origen |
|---|---|---|
| `docs/contratos_api.md` §1 | Regla de tasa vigente (D1) y datos de idempotencia (D6) | D1, D6 |
| `docs/contratos_api.md` §2.4, §10, §11 | Quitar el reinicio de la demo y `DEMO_HABILITADA` | D2, D11 |
| `docs/contratos_api.md` §3 | `no_encontrado` y `error_interno` si faltan | S2 |
| `docs/contratos_api.md` §5.3, §7 | Movimientos solo completadas; `GET /api/envios?estado=pausada` | D3 |
| `docs/contratos_api.md` §8 | Un chat activo por persona | D4 |
| `docs/modelo_datos.md` §2 | `OPERACION \|\|--o{ EVALUACION_RIESGO`; vale la más reciente | D5 |
| `docs/modelo_datos.md` §3.4, §3.5 | `JSON` → `JSONB`; tabla de fechas de auditoría; columnas aceptadas | D7 |
| `docs/modelo_datos.md` | Tasa vigente; índice único de vínculo activo por persona | D1, D4 |
| `db/PLAN.md` §2 | Agregar `tests/test_carga.py`, `tests/test_permisos.py`, `herramientas/consultas.py`, `Dockerfile.pruebas`, `requirements-dev.txt` y `herramientas/reiniciar_demo.sh` | Observaciones §5, D2 |
| `db/PLAN.md` §3 | Confirmar que no queda `ALTER DATABASE CURRENT` (ya corregido) | Observaciones §5 |
| `db/PLAN.md` Hito 3 | Índice de pausadas: `(disponible_desde) WHERE estado = 'pausada'` | Observaciones §5 |
| `db/PLAN.md` Hito 7 | Advertencia: nunca `ON CONFLICT DO NOTHING` en `asiento` | Observaciones §3.1 |
| `db/PLAN.md` | Hito 11 nuevo (sección 4) | D2, D4, D7 |
| `infra/CONTENEDORES.md` §4.2 | `entrypoint.sh` real: ejecuta `crear_bd.py` solo si existe; `mandale_app` lo crea `infra/postgres/init/` | Observaciones §5 |
| `infra/CONTENEDORES.md` §5 | Swagger con `drf-spectacular-sidecar` y `SpectacularSwaggerSplitView` (la CSP bloquea el CDN) | Observaciones §5 |
| `infra/CONTENEDORES.md` §6 | Caddyfile: agregar `/admin` (sin barra) a la ruta del backend | Observaciones §5 |
| `infra/CONTENEDORES.md` §7, §8 | Servicio `pruebas_db` (perfil `pruebas`), `POSTGRES_LECTURA_PASSWORD`, variables por servicio | Observaciones §5, S1 |
| `bot/PLAN.md` §4, §6 | Estructura `bot/bot/`, `infra/env/bot.env`, Python 3.12 | D12, D13, S1 |
| `README.md` | Orden de arranque correcto: `migrate` → `crear_bd.py` → `cargar_semilla` (hoy dice que aplica el esquema y después `migrate`) | Revisión |
| `README.md` | Quitar la nota de pasos que se omiten "mientras no existan": los hitos de `db/` ya están | Revisión |
| `README.md` | Cómo preparar `infra/env/` y cómo reiniciar la demo | S1, D2 |

---

## 4. Trabajo que sale de estas decisiones

### Base de datos: Hito 11 "Ajustes por decisiones"

1. Índice único parcial de vínculo de Telegram activo por `usuario_id` (D4), con prueba.
2. `creado_en` y `actualizado_en` en `preferencia` (D7), con prueba de que `crear_bd.py` sigue siendo repetible.
3. `herramientas/reiniciar_demo.sh` y el respaldo de referencia `semilla.dump` (D2), con prueba de que las
   cifras vuelven a las de la §12 del contrato.
4. Aceptación: todas las pruebas en verde (179 + las nuevas), `verificar.py` 6 de 6, commit pequeño.

### Backend (se incorpora al plan del backend cuando se escriba)

1. Borrar `apps/telegram/permisos.py` (D10).
2. `handler404` y `handler500` en JSON (S2).
3. Leer `DATABASE_URL` (`mandale_app`) y la URL de administrador por separado (S1).
4. Movimientos solo completadas y `GET /api/envios?estado=pausada` (D3).
5. Vinculación que desactiva el chat anterior (D4).
6. Reintento único ante `UniqueViolation` en `fn_registrar_operacion` (D6).
7. `actualizado_en` en `PATCH /api/preferencias` (D7).
8. Tasa siempre desde `v_tasa_vigente` (D1).

### Infraestructura

1. `infra/env/` con los tres archivos y sus ejemplos; `docker-compose.yml` con un `env_file` por servicio (S1).
2. Caddyfile con `/admin` sin barra.
3. Antes de la demo: *snapshot* de Lightsail y `semilla.dump` probado con `reiniciar_demo.sh`.

### ML

- `features.csv` **no** vuelve al generador. `ml/entrenar.py` calcula las features desde `ml/data/completo/`
  usando el mismo código del motor de riesgo (`backend/apps/riesgo/`), para que entrenamiento y producción
  calculen igual.
- Versiones fijas iguales a `backend/requirements.txt`: `xgboost` 3.4.1, `scikit-learn` 1.9.1, `joblib` 1.6.0.
- Pendiente previo: `docs/motor_riesgo.md` (especificación de R1 a R11, niveles, piso y tope).

### Repositorio

- Subir el commit del Hito 10 (`341bd09`), `OBSERVACIONES_Y_PENDIENTES.md` y este documento a `origin/main`.
- Marcar D1 a D13 como resueltas en `db/PENDIENTES.md` y `backend/PENDIENTES.md`, con enlace a este documento.

---

## 5. Envíos desde cualquier moneda (`docs/PLAN_MULTIMONEDA.md`, aprobadas el 28-11-2026)

- **DM1.** La recarga se mantiene solo cuando la moneda de origen es USD; con otro origen se ignora `recargar`.
- **DM2.** La comisión se cobra en la moneda de origen (convertida desde la comisión en USD de la ruta); `comision_usd` se sigue guardando en USD.
- **DM3.** El destinatario recibe en la moneda de su país (`destinatario.moneda`).
- **DM4.** Margen de cambio de 1,5 %, aplicado una sola vez y solo si la moneda de origen y la de destino son distintas.
- **DM5.** La recarga dentro de un envío lleva el mismo margen de 1,5 % que una conversión (si no, recargar dentro de un envío saldría más barato que convertir). La §12 no cambia: la recarga de la semilla ya está guardada.
- **DM6.** El monto mínimo de una conversión es el equivalente a 1 USD en la moneda de origen (por ejemplo, 4000 COP o 1400 ARS).
