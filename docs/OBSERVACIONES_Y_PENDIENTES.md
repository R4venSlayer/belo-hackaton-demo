# Mándale: observaciones, hallazgos y decisiones pendientes

> Estado al 28-11-2026, después de la revisión final de `db/` (guía, sección 3.3).
> Consolida lo anotado en `db/PENDIENTES.md`, `backend/PENDIENTES.md` y lo observado al montar Docker.
> Los detalles técnicos de cada decisión siguen en el `PENDIENTES.md` de cada carpeta.
>
> **Actualización 28-11-2026:** las decisiones D1 a D13, los hallazgos de seguridad (S1 a S3) y las correcciones
> a los documentos de este informe quedaron **resueltos en [DECISIONES.md](DECISIONES.md)** y aplicados (Hito 11
> de `db/`, backend e infraestructura). Este documento se conserva como registro de la revisión; donde difiera,
> manda `DECISIONES.md`.

## Resumen

| Área | Estado |
|---|---|
| **Infraestructura** (Docker, PostgreSQL 16, Caddy) | Funciona en local: `db` y `app` sanos, `web` y `bot` corriendo. Sin probar en Lightsail ni con HTTPS |
| **Base de datos** (`db/`) | **Plan completo**: hitos 1 a 10, 179 pruebas en verde, definición de terminado cumplida |
| **Backend** (`backend/`) | Solo configuración: JWT, errores del contrato, permisos del bot. Faltan casi todos los endpoints del contrato |
| **Bot** (`bot/`) | Esqueleto mínimo previo al plan. El plan del bot no se ha empezado |
| **Frontend** (`frontend/`) | Página de prueba que consulta `/api/salud`. Sin desarrollar |
| **ML** (`ml/`) | Generador v2 y semilla de Valeria listos. Falta `riesgo.joblib` y el conjunto para entrenar |

Commits: los hitos 1 a 9 están en `origin/main`; el Hito 10 (`341bd09`) y este documento están solo en local.

---

## 1. Decisiones pendientes

Cada una indica dónde se nota y qué se hizo mientras tanto. **D1 a D3 afectan cifras o la demo.**

| # | Decisión | Opciones | Mientras tanto | Dónde |
|---|---|---|---|---|
| **D1** | **Tasa vigente.** La serie simulada de ARS llega a 1.400 el 30-11-2026; con `vigente_desde <= now()` (hoy 28-11) da 1.387,33 y no coinciden los 3.105,36 USD ni el +21,95 % del contrato | (a) Última de la serie, sin mirar la fecha. (b) Filtrar por fecha y extender la serie o ajustar el contrato | (a): `v_tasa_vigente` toma la más reciente | `db/sql/070_vistas.sql` |
| **D2** | **Reinicio de la demo** (`POST /api/demo/reiniciar`, contrato §10) frente a asientos que no se pueden editar ni borrar, y `mandale_app` sin `DELETE` | (a) Asientos inversos: respeta el libro mayor, pero las operaciones quedan. (b) Script de administración como `mandale_admin` que desactiva el trigger solo durante el reinicio. (c) Restaurar un respaldo (`respaldar.sh`) | Nada implementado | `db/sql/060_funciones.sql`, backend |
| **D3** | **Movimientos visibles.** `v_movimiento` solo muestra operaciones `completada` (regla general del plan) | (a) Solo completadas. (b) Incluir `pausada` y `pendiente` para que la persona vea un envío en pausa | (a) | `db/sql/070_vistas.sql` |
| D4 | **Vínculos de Telegram por persona.** El modelo no limita cuántos chats activos tiene una persona | (a) Varios. (b) Uno solo (índice único parcial por `usuario_id`) | (a). Un mismo chat sí es único entre activos | `db/sql/050_canales.sql` |
| D5 | **Evaluaciones por operación.** El diagrama del modelo dice 0 o 1; el contrato §7.4 reevalúa y devuelve otro `evaluacion_id` | (a) Varias y corregir el diagrama. (b) Una y actualizarla | (a) | `docs/modelo_datos.md` §2 |
| D6 | **Firma de `fn_registrar_operacion(jsonb, jsonb)`** y datos que definen "la misma operación" para la idempotencia (tipo, monto_origen, moneda_origen, destinatario_id, comercio_id) | Confirmar con el backend | Implementada así | `db/sql/060_funciones.sql` |
| D7 | **Fechas de auditoría incompletas.** El modelo pide `creado_en`/`actualizado_en` en las tablas transaccionales, pero `dispositivo` y `preferencia` no tienen ninguna, y `evaluacion_riesgo`, `reporte_fraude` y `notificacion` no tienen `actualizado_en` | Agregarlas o aclarar en el modelo cuáles son transaccionales | Se siguió la lista de tablas del Hito 4 | `db/sql/020_cuentas.sql`, `040`, `050` |
| D8 | **`notificacion.tipo` como valor cerrado** (`envio_entregado`, `cobro_duplicado`, `pausa_lista`) | Mantener o ampliar | Cerrado con `CHECK` | `db/sql/050_canales.sql` |
| D9 | **`mandale_app` sin `DELETE` en ninguna tabla.** El plan solo lo exige en `asiento` y `operacion` | Dar `DELETE` puntual si el backend lo necesita (p. ej. tokens vencidos) | Sin `DELETE` | `db/sql/090_permisos.sql` |
| D10 | **`EsBot` duplicado con `ClaveServicio`** (permiso viejo y autenticación nueva del bot) | Eliminar `apps/telegram/permisos.py` o mantenerlo | Ambos existen | `backend/apps/telegram/` |
| D11 | **`DEMO_HABILITADA`**: la nombra el contrato §10 pero no está en `.env.example` ni en `CONTENEDORES.md` | Agregarla | Falta | `.env.example`, contrato |
| D12 | **Estructura del bot.** `bot/PLAN.md` pone `__main__.py`, `tests/` y `.env.example` en `bot/`; `CONTENEDORES.md` usa un paquete `bot/bot/` y un solo `.env.example` en la raíz | Elegir una al empezar el Hito 1 del bot | Hoy es `bot/bot/` | `bot/PLAN.md` §4 |
| D13 | **Versión de Python del bot**: `bot/PLAN.md` dice 3.11; `CONTENEDORES.md`, 3.12 | Unificar | 3.12 | `bot/PLAN.md` §6 |

---

## 2. Hallazgos de la revisión final de `db/`

### 2.1 Definición de terminado (`db/PLAN.md` §11): cumplida

| Punto | Evidencia |
|---|---|
| Hitos 1 a 10 con pytest en verde | 179 pruebas en 35 s (`docker compose --profile pruebas run --rm pruebas_db`) |
| `crear_bd.py` desde cero y repetible | Base nueva: 17 tablas y 8 vistas; segunda aplicación sin errores; corre en cada arranque de `app` |
| Carga de la semilla y `verificar.py` | Base real: 144 operaciones y 153 asientos, 6 de 6 chequeos en OK. Set completo (40.932 operaciones): carga en ~22 s, 6 de 6 en OK |
| Cifras de Valeria | Resumen de noviembre, envíos a Mamá, cobro duplicado, saldos (1.941,50 USD y 1.629.400 ARS), conversiones, gasto por categoría y rendimiento |
| Roles | 24 pruebas; Django conecta como `mandale_app` y no puede borrar asientos |
| `db/README.md` | Comandos probados, incluido respaldo y restauración |
| `db/PENDIENTES.md` | Decisiones de cada hito |

### 2.2 Esquema frente a `docs/modelo_datos.md`

**Coincide por completo** (comparado con un script contra la base real):
- las 17 tablas MVP, sin tablas de más ni de menos;
- todas las columnas, con el mismo tipo y la misma regla de nulos;
- las 7 restricciones de unicidad, el vínculo de Telegram único entre activos y los 8 índices del modelo.

**Columnas de más** (según la convención del modelo para tablas transaccionales):
- `creado_en` y `actualizado_en` en `usuario`, `cuenta`, `destinatario` y `operacion`;
- `creado_en` en `token_vinculacion` (el modelo define el vencimiento como "creado + 10 min").

**Diferencias de semántica:** D1 (tasa vigente), D5 (evaluaciones por operación) y el tipo JSON: el
modelo dice `JSON` y la base usa `JSONB`, que el propio modelo admite en su §5.

**Agregados que el modelo no pide** (no lo contradicen):
- **`CHECK` de integridad:** formato de códigos y de hashes SHA-256; decimales de 0 a 6; tasas, montos y
  probabilidades positivos o en rango; forma de los JSON; coherencia de fechas en dispositivo, token y
  vínculo; una operación no puede ser su propio padre; un asiento no puede ser 0.
- **7 índices extra** para búsquedas del contrato: última evaluación, reportes por operación, tokens y
  vínculos por usuario, notificaciones por usuario, asientos por operación y operaciones pausadas.
- **Valores por defecto:** `saldo` y `version` en 0, `confiable = false`, `ocultar_montos_telegram = false`,
  `idioma = 'es'`.
- **Validación en el trigger:** un asiento solo puede mover cuentas del usuario de la operación (`cuenta_ajena`).

**Descrito en el modelo pero no exigido por la base:** correos sintéticos con dominio `.test`. Los datos lo
cumplen, pero no hay restricción.

### 2.3 Rendimiento

Con el set completo y `ANALYZE`: `resumen_mes` tarda 0,2 ms y `movimientos` 0,8 ms. Ninguno recorre
`operacion` entera; usan `ix_operacion_usuario_fecha` e `ix_operacion_usuario_tipo_fecha`.

---

## 3. Observaciones técnicas importantes

1. **Asientos y `ON CONFLICT` (trampa evitada).** En `asiento`, `INSERT ... ON CONFLICT DO NOTHING` falla en
   silencio: el trigger suma el saldo antes de que PostgreSQL detecte el duplicado. `cargar_csv.py` excluye
   antes los asientos existentes. **Cualquier código nuevo que inserte asientos debe usar
   `fn_registrar_operacion` y nunca `ON CONFLICT`.**
2. **Errores de la base para el backend:** el mensaje es el código del contrato. `saldo_insuficiente` y
   `asiento_inmutable` (P0001), `clave_repetida_otros_datos` (23505), `cuenta_ajena` (23514) y
   `cuenta_inexistente` (23503). El detalle nunca incluye montos.
3. **Ajustes de `inspectdb` (verificado):** genera `managed = False`, pero el backend debe ajustar a mano tres
   cosas: `auth_user_id` como `OneToOneField` a `AUTH_USER_MODEL` (no lo detecta); los valores por defecto de
   la base (Django enviaría `NULL`; usar `db_default`); y crear asientos solo con `fn_registrar_operacion`.
4. **Meses y años en UTC.** Un ingreso del 30-11 a las 23:30 en Colombia cuenta en diciembre. La zona de la
   persona se aplica solo al mostrar (contrato §1).
5. **La serie de tasas termina el 30-11-2026.** Después de esa fecha no hay tasas nuevas: las cifras siguen
   igual con D1 (a), pero cualquier lógica que busque la tasa "de hoy" no encontrará filas.
6. **Contraseñas de los roles en cada arranque.** `crear_bd.py` asigna la de `mandale_app` (y la de
   `mandale_lectura` si existe `POSTGRES_LECTURA_PASSWORD`) desde el entorno. Cambiar la clave en `.env` ya no
   exige recrear el volumen. Los nombres de rol son fijos: si cambia `POSTGRES_APP_USER`, hay que cambiar
   también `090_permisos.sql`.

### 3.1 Seguridad (hallazgo nuevo)

- **`bot` y `app` reciben todo `infra/.env` por `env_file`.** Eso incluye `POSTGRES_PASSWORD`, la
  `DATABASE_URL` de `mandale_admin` (superusuario), `JWT_SIGNING_KEY`, `DEMO_PASSWORD` y `GEMINI_API_KEY`.
  El bot no usa la base, así que no necesita ninguna de ellas. `app` necesita la `DATABASE_URL` de
  administrador solo para `crear_bd.py` y `cargar_csv.py` al arrancar.
  → **Recomendación:** pasar al bot solo `TELEGRAM_TOKEN`, `SERVICE_KEY`, `BOT_USERNAME`, `USE_MOCK` y
  `LOG_LEVEL`, como ya se hace con `db`. Viene del diseño de `CONTENEDORES.md` §7: decidir antes de Lightsail.
- **404 en HTML bajo `/api`.** Una ruta que no existe (hoy, por ejemplo, `/api/me`) responde con la página HTML
  de Django y no con el JSON `{"error", "mensaje"}` del contrato §3, porque no pasa por el manejador de DRF.
  → Agregar `handler404` y `handler500` en JSON para `/api`.
- **Respaldos con hashes de contraseñas.** `respaldar.sh` incluye `public.auth_user`. `respaldos/` y `*.dump`
  están en `.gitignore`; guardarlos fuera del repositorio.

---

## 4. Trabajo pendiente por área

### Backend (`backend/PENDIENTES.md`)
- Endpoints de autenticación del contrato §2.1: `/api/auth/token`, `/renovar`, `/salir` y `GET /api/me`, con
  el refresh solo en la cookie `__Host-mandale_refresh` y `X-Requested-With` obligatorio.
- Distinguir `token_expirado` de `sesion_expirada` (simplejwt devuelve `token_not_valid` en ambos casos).
- `ClaveServicio`: traducir `X-Chat-Id` al usuario vinculado y responder `403 no_vinculado`.
- **`cargar_semilla`:** crear el usuario de Django de Valeria con `DEMO_PASSWORD` (mínimo 12 caracteres) y llenar
  `mandale.usuario.auth_user_id`. **Sin esto, Valeria no puede iniciar sesión.**
- Modelos `managed = False` (punto 3, observación 3), endpoints de §4 a §10 y motor de riesgo en `apps/riesgo/`.
- Serie mensual de tasas (`serie_tasa`, §5.6) y `total_usd` (§5.1): no son consultas del plan de `db/`.
- 404/500 en JSON (3.1), D10 y D11.

### Bot (`bot/PLAN.md`)
- El plan no se ha empezado: hay un esqueleto que responde `/ayuda` y `/estado` y espera sin conectarse si falta
  `TELEGRAM_TOKEN`. El Hito 1 del plan pide fallar con un mensaje claro en ese caso.
- Resolver D12 y D13 al empezar. `API_URL` ya es la misma en el plan y en el compose (`http://app:8000/api`).

### Frontend
- Sin desarrollar: solo una página de prueba. Seguir la guía de almacenamiento seguro del contrato §2.2 (token en
  memoria, renovación con la cookie, una sola renovación a la vez).
- **No verificado:** el registro del service worker. El navegador integrado de la app lo bloquea; el servidor
  entrega bien `/sw.js`. Probar en Chrome (DevTools → Application → Service Workers) y en el celular con HTTPS.

### ML (`ml/`)
- **Falta `ml/artefactos/riesgo.joblib`.** El backend arranca igual (solo reglas) y lo avisa en el log.
- **El generador v2 ya no produce `features.csv`**, que el v1 creaba para entrenar XGBoost. Hay que calcularlo a
  partir de `operacion.csv` del set completo o volver a agregarlo al generador.
- Versiones de `xgboost`, `scikit-learn` y `joblib` del entrenamiento iguales a las de `backend/requirements.txt`
  (3.4.1, 1.9.1 y 1.6.0).
- Se corrigió `generar_datos.py` para que imprima bien en la consola de Windows (`cp1252`): no cambia los datos.

### Infraestructura
- **Sin probar:** HTTPS y certificado en Lightsail, instalación de la PWA en el celular, bot en Telegram real.
- Revisar 3.1 (variables por servicio) antes de desplegar.
- Volumen viejo `infra_datos` (de cuando la base era SQLite): ya no se usa. Se puede borrar con
  `docker volume rm infra_datos`.
- Antes de la demo: *snapshot* de Lightsail y un respaldo con `db/herramientas/respaldar.sh`.

---

## 5. Correcciones sugeridas a los documentos

| Documento | Corrección |
|---|---|
| `db/PLAN.md` §3 | Quitar `ALTER DATABASE CURRENT ...`: PostgreSQL no lo acepta. Ya lo hace `crear_bd.py` con el nombre de `POSTGRES_DB` |
| `db/PLAN.md` Hito 3 | Índice de pausadas: usar `(disponible_desde) WHERE estado = 'pausada'`, como el ejemplo de §6. Incluir `estado` no aporta dentro de un índice parcial |
| `db/PLAN.md` Hito 7 | Advertir que en `asiento` no se puede usar `ON CONFLICT DO NOTHING` (punto 3, observación 1) |
| `db/PLAN.md` §2 | Agregar `tests/test_carga.py`, `tests/test_permisos.py`, `herramientas/consultas.py`, `Dockerfile.pruebas` y `requirements-dev.txt` |
| `docs/modelo_datos.md` §2 | `OPERACION \|\|--o{ EVALUACION_RIESGO` si se confirma D5 |
| `docs/modelo_datos.md` §3.4 y §3.5 | `JSON` → `JSONB`; aclarar qué tablas llevan `creado_en`/`actualizado_en` (D7) |
| `infra/CONTENEDORES.md` §4.2 | `entrypoint.sh` real: ejecuta `crear_bd.py` solo si existe, y el usuario `mandale_app` lo crea `infra/postgres/init/` |
| `infra/CONTENEDORES.md` §6 | Caddyfile: agregar `/admin` (sin barra) a la ruta del backend; si no, `/admin` cae en la PWA |
| `infra/CONTENEDORES.md` §5 | Swagger con `drf-spectacular-sidecar` y `SpectacularSwaggerSplitView` (la CSP bloquea el CDN) |
| `infra/CONTENEDORES.md` §7 y §8 | Servicio `pruebas_db` (perfil `pruebas`); `POSTGRES_LECTURA_PASSWORD`; variables por servicio (3.1) |
| `docs/contratos_api.md` §10 | Agregar `DEMO_HABILITADA` a las variables (D11) y definir D2 |
| `bot/PLAN.md` | Resolver D12 y D13 |

---

## 6. Cómo verificar el estado actual

Desde `infra/`:

```bash
docker compose ps                                                # db y app "healthy"
docker compose --profile pruebas run --rm pruebas_db             # 179 pruebas de db/
docker compose exec app python db/herramientas/verificar.py      # 6 chequeos de integridad
curl http://localhost/api/salud                                  # {"ok":true}
```

## 7. Envíos desde cualquier moneda (`docs/PLAN_MULTIMONEDA.md`): preguntas abiertas tras M0

M0 (contrato) quedó hecho: campos opcionales de la sección 4 del plan en `docs/contratos_api.md` §3, §5.3 y §7.0 a §7.9,
y DM1 a DM4 en `docs/DECISIONES.md` §5. La §12 del contrato no cambió. Antes de M1 conviene responder:

1. **Nombres de los hitos.** El plan los llama B1 a B6 y no tiene M0; las instrucciones hablan de M0 a M6 (sin M5).
   Para M0 se tomó "llevar la sección 4 del plan al contrato". ¿M1 = B1 (cálculo puro), M2 = B2, M3 = B3, M4 = B4 y
   M6 = B6? ¿B5 (asistente y borrador) queda fuera o es otro hito?
2. **Redondeo de `costo_total_usd` y `cambio_usd`.** El plan no lo dice; los casos de referencia muestran 2 decimales
   (2,64; 3,50). ¿2 decimales, redondeo normal (mitad hacia arriba)?
3. **¿De qué ruta es `costo_total_usd`?** En el contrato quedó a nivel de la respuesta, para la ruta recomendada (cada
   ruta trae su `comision_origen` y `debito_origen`). ¿Se quiere también por ruta?
4. **Campo existente `tasa`.** Hoy es la tasa neta del proveedor por USD. En el contrato quedó igual a
   `tasa_aplicada` (con origen USD significa lo mismo). Con otro origen pasa a ser "por unidad de la moneda de
   origen". ¿Correcto, o `tasa` debe quedar siempre por USD?
5. **Dependencia de A1.** El plan exige la fase 1 de `backend/PLAN.md` (tasas desde la base) antes de B2. Hoy solo está
   el paso 1.1 (pruebas); A1 y A2 siguen sin corregir. ¿Se hace la fase 1 antes de M2?
6. **Cambio de cifra visible.** Con un solo margen de 1,5 %, 200 USD a Mamá pasan de 1.392 BOB (ejemplo anterior del
   contrato) o 1.371,19 BOB (cálculo actual del backend, doble margen) a 1.371,12 BOB. Avisar al equipo de la PWA y del bot.

### Respuestas (29-11-2026) — preguntas resueltas

Fuente: `docs/PLAN_MULTIMONEDA.md` (versión con hitos M0 a M6; la versión B1 a B6 era un borrador que quedó en disco
por error).

1. ✅ **Hitos.** La versión correcta del plan tiene M0 a M6. Equivalencia con el borrador: B1 = **M2**, B2 + B3 = **M3**,
   B4 se reemplaza por **M1** (la corrección de movimientos va en `v_movimiento`, en `db/`), B5 = **M4** (el asistente
   sí entra), B6 = **M6**. **M5** es la PWA. M0 se interpretó bien, pero le faltan dos filas que el borrador no tenía:
   §5.3 (en envíos, `monto` y `moneda` de la cuenta de origen, comisión incluida) y §9.3/§9.4 (`moneda_pago`,
   opcional). Agregarlas antes de M1.
2. ✅ **Redondeo.** `cambio_usd` a 2 decimales, mitad hacia arriba (`ROUND_HALF_UP`), y
   `costo_total_usd = comision_usd + cambio_usd`, para que la suma coincida con lo que se muestra.
3. ✅ **Por ruta: sí.** Cada ruta trae su `costo_total_usd` (con 200 USD: QR 3,50 y bancaria 7,00). El de primer nivel
   se mantiene como el de la ruta recomendada, por compatibilidad.
4. ✅ **`tasa` = `tasa_aplicada` es correcto:** unidades de la moneda destino por 1 unidad de la moneda de origen. Con
   origen USD significa lo mismo que hoy. Dejarlo escrito en el contrato §7.2.
5. ✅ **Sí: primero la fase 1** de `backend/PLAN.md` (pasos 1.2 a 1.4: A1, A2 y A3). Después, lo pendiente de M0, M1 y M2.
6. ✅ **Aviso enviado al equipo** de la PWA y el bot: 200 USD a Mamá muestran 1.371,12 BOB cuando el backend aplique M2;
   actualizar textos y pruebas con 1.392 o 1.371,19.

Agregado a M3: `Usuario.cuenta()` hoy usa `get_or_create` y crea cuentas vacías al cotizar. Separarla en `cuenta()`
(solo busca; `400 datos_invalidos` si no existe) y `cuenta_o_crear()` (solo para acreditar), con su prueba.
