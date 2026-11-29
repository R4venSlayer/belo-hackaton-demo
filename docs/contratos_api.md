# Mándale: contrato de la API

> Fuente de verdad de la comunicación entre **frontend (PWA)**, **bot de Telegram** y **backend (Django + DRF)**.
> Los datos salen de la base PostgreSQL (`docs/modelo_datos.md`); los mockups son solo referencia visual.
> Los ejemplos usan la semilla de Valeria (`ml/data/semilla/`).
>
> **Regla de cambios:** cualquier cambio a este documento se avisa al equipo **antes** de implementarlo.
> Agregar campos opcionales está permitido; quitar o renombrar campos, no, sin acuerdo.

---

## 1. Convenciones

| Tema | Regla |
|---|---|
| **Base** | Todas las rutas bajo `/api`. En el navegador: `https://<dominio>/api/...`. Desde el bot (red interna): `http://app:8000/api/...` |
| **Barra final** | Sin barra final: `/api/me/resumen`, no `/api/me/resumen/` |
| **Formato** | JSON, UTF-8, nombres en `snake_case` y en español |
| **Montos** | Números JSON con hasta 6 decimales (`1941.5`, `0.5`). El backend usa `Decimal` y serializa con `COERCE_DECIMAL_TO_STRING = False`. **El frontend y el bot no hacen aritmética de dinero:** solo muestran |
| **Monedas** | Códigos de `moneda.codigo` (`USD`, `ARS`, `BOB`, `USDT`…) |
| **Fechas** | ISO 8601 en UTC con `Z`: `2026-11-05T15:00:00Z`. Meses como `YYYY-MM`. La zona horaria de la persona la aplica el frontend al mostrar |
| **Identificadores** | UUID en texto |
| **Paginación** | `limite` (por defecto 20, máximo 100) y `cursor` (opaco). La respuesta trae `siguiente_cursor` o `null` |
| **Idempotencia** | Las operaciones que mueven plata exigen `clave_idempotencia` (UUID generado por el cliente). Repetir la misma clave con los mismos datos (`tipo`, `monto_origen`, `moneda_origen`, `destinatario_id` y `comercio_id`) devuelve el mismo resultado, sin duplicar; con otros datos, `409 clave_repetida_otros_datos` (`docs/DECISIONES.md` D6) |
| **Tasa vigente** | La tasa vigente es la última registrada para cada par, sin importar la fecha. Con datos simulados, las cifras no cambian según el día (`docs/DECISIONES.md` D1) |
| **Documentación viva** | drf-spectacular: OpenAPI en `/api/schema` y Swagger en `/api/docs`. Debe coincidir con este documento |

### Encabezados

| Encabezado | Quién lo envía | Para qué |
|---|---|---|
| `Authorization: Bearer <access>` | PWA | Token de acceso JWT (sección 2) |
| `X-Requested-With: mandale-pwa` | PWA | Obligatorio en `/api/auth/*`: un encabezado propio obliga a que la petición venga del mismo origen (defensa CSRF adicional) |
| `X-Dispositivo: <uuid>` | PWA | Identificador del navegador, generado una vez y guardado en `localStorage`. El backend guarda su hash en `dispositivo` |
| `X-Service-Key: <secreto>` | Bot | Autentica al bot (`SERVICE_KEY` en `.env`) |
| `X-Chat-Id: <id>` | Bot | Chat de Telegram; el backend lo traduce al usuario vinculado |
| `Idempotency-Key` | — | **No se usa**: la clave va en el cuerpo (`clave_idempotencia`) |

---

## 2. Autenticación

### 2.1 Persona (PWA): OAuth2 con tokens JWT

Inicio de sesión con correo y contraseña. El backend emite un **token de acceso** (JWT, corto) y un **token de renovación** (largo, rotativo). Se usa el formato de token *Bearer* de OAuth 2.0. Implementación: `djangorestframework-simplejwt` con rotación y lista negra.

| Token | Duración | Dónde vive | Cómo viaja |
|---|---|---|---|
| Acceso | 15 minutos | **Solo en memoria** de la PWA (una variable), nunca en `localStorage`, `sessionStorage` ni IndexedDB | Encabezado `Authorization: Bearer <access>` |
| Renovación | 7 días, **rota en cada uso** | Cookie `__Host-mandale_refresh` con `HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/` | La envía el navegador solo; JavaScript no puede leerla |

**`POST /api/auth/token`**: iniciar sesión
```http
POST /api/auth/token
X-Requested-With: mandale-pwa
Content-Type: application/json

{"email": "valeria@demo.mandale.test", "password": "••••••••"}
```
```http
200 OK
Set-Cookie: __Host-mandale_refresh=<refresh>; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=604800

{"access": "eyJhbGciOi…", "token_type": "Bearer", "expires_in": 900,
 "usuario": {"id": "00000000-0000-4000-8000-00000000a1e1", "nombre": "Valeria Rojas", "pais": "AR"}}
```
- El token de renovación **no** va en el cuerpo de la respuesta.
- Errores: `401 credenciales_invalidas` (mismo mensaje si el correo no existe o si la contraseña es incorrecta), `429 demasiados_intentos` (máximo 5 intentos por minuto por IP), `403 origen_no_permitido` (falta `X-Requested-With`).

**`POST /api/auth/token/renovar`**: obtener un acceso nuevo
```http
POST /api/auth/token/renovar
X-Requested-With: mandale-pwa
(sin cuerpo; la cookie viaja sola)
```
```http
200 OK
Set-Cookie: __Host-mandale_refresh=<refresh nuevo>; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=604800

{"access": "eyJhbGciOi…", "token_type": "Bearer", "expires_in": 900}
```
- **Rotación:** cada renovación entrega un refresh nuevo y el anterior pasa a la lista negra. Un refresh ya usado se rechaza.
- Errores: `401 sesion_expirada` (sin cookie, vencida, revocada o ya usada), `403 origen_no_permitido`.

**`POST /api/auth/salir`**: cerrar sesión
- Envía la cookie y `X-Requested-With`. El backend pone el refresh en la lista negra y borra la cookie (`Max-Age=0`). Respuesta `204`.

**`GET /api/me`**: datos de la persona autenticada (requiere acceso válido).
```json
{"id": "00000000-0000-4000-8000-00000000a1e1", "nombre": "Valeria Rojas", "email": "valeria@demo.mandale.test",
 "pais": "AR", "segmento": "freelancer", "telegram_vinculado": false}
```

**Reglas:**
- **No hay registro público ni recuperación de contraseña** en la hackatón. Las cuentas con acceso se crean al cargar la semilla (Valeria), con la contraseña de la variable `DEMO_PASSWORD`.
- Las contraseñas se guardan solo como hash (Argon2) en la tabla de usuarios de Django; nunca en `mandale.usuario`, en los CSV ni en los logs.
- El JWT de acceso solo lleva `sub` (id del usuario de Django), `exp`, `iat`, `jti` y `token_type`. Nada de datos financieros.
- Cuando el acceso vence, cualquier endpoint protegido responde `401 token_expirado`.

### 2.2 Guía para la PWA: almacenamiento seguro

1. **Al iniciar sesión:** guardar `access` en una variable del módulo de autenticación (memoria). No guardarlo en ningún almacenamiento del navegador.
2. **Al recargar la página o abrir otra pestaña:** el acceso se pierde, y es lo esperado. Llamar a `POST /api/auth/token/renovar`: si responde `200`, la sesión sigue; si responde `401`, mostrar el inicio de sesión.
3. **Renovación anticipada:** renovar unos 60 segundos antes de que venza (`expires_in`).
4. **Si una llamada responde `401 token_expirado`:** renovar una vez y reintentar esa llamada una sola vez. Si la renovación falla, cerrar la sesión en la interfaz.
5. **Evitar renovaciones simultáneas:** si varias llamadas fallan a la vez, compartir una sola promesa de renovación. Con rotación, dos renovaciones en paralelo invalidan la sesión.
6. **`fetch` con `credentials: "same-origin"`** (el valor por defecto), para que la cookie viaje en `/api/auth/*`. Como la PWA y la API comparten dominio, no hace falta CORS.
7. **Service worker:** no cachear nada bajo `/api/`, solo los archivos estáticos de la PWA.
8. **Cerrar sesión:** llamar a `/api/auth/salir` y borrar la variable en memoria.
9. **XSS:** el token en memoria depende de que no se inyecte código. No usar `dangerouslySetInnerHTML` con datos del servidor y respetar la política de seguridad de contenido (CSP) que entrega Caddy.
10. **En local** (`http://localhost`), Chrome y Firefox aceptan cookies `Secure`, así que la cookie funciona igual sin HTTPS.

### 2.3 Bot

- Toda llamada lleva `X-Service-Key`. Sin ella o incorrecta: `401 no_autorizado`.
- Los endpoints de datos personales (`/api/me/*`) además requieren `X-Chat-Id` de un chat **vinculado**; si no: `403 no_vinculado`.
- `/api/ia/analizar-estafa` y `/api/telegram/confirmar` solo requieren `X-Service-Key` (sirven a chats sin vincular).

### 2.4 Quién puede llamar qué

| Endpoint | PWA (token) | Bot (clave + chat vinculado) | Bot (solo clave) |
|---|---|---|---|
| `/api/auth/token`, `/api/auth/token/renovar`, `/api/auth/salir` | Sin token (credenciales o cookie) | No | No |
| `/api/me`, `/api/me/*` (consultas) | Sí | Sí | No |
| `/api/destinatarios`, `/api/envios/*`, `/api/me/preferencias` | Sí | **No** | No |
| `/api/me/dispositivos`, `/api/me/dispositivos/{id}/revocar` | Sí | **No** | No |
| `GET /api/envios?estado=pausada` (solo lectura, 7.10) | Sí | Sí | No |
| `/api/conversiones/cotizar`, `/api/conversiones` (7.11) | Sí | **No** | No |
| `/api/telegram/vincular`, `/api/telegram/estado` | Sí | No | No |
| `/api/telegram/confirmar` | No | — | Sí |
| `/api/telegram/desvincular` | Sí | Sí | No |
| `/api/ia/interpretar-envio` | Sí | No | No |
| `/api/ia/asistente` | Sí | No | No |
| `/api/ia/interpretar` | Sí | Sí | No |
| `/api/ia/analizar-estafa` | Sí | Sí | Sí |
| `GET /api/credito/perfil`, `GET /api/creditos`, `GET /api/creditos/{id}` | Sí | Sí | No |
| `/api/credito/*` y `/api/creditos/*` (simular, ofertas, aceptar, pagar, arrepentimiento, PATCH) | Sí | **No** | No |
| `GET /api/fondos`, `GET /api/fondos/{codigo}/serie`, `GET /api/me/inversiones` | Sí | Sí | No |
| `POST /api/inversiones/simular`, `POST /api/inversiones/ordenes` | Sí | **No** | No |
| `/api/salud`, `/api/catalogos` | Sin autenticación | | |

**El bot nunca puede crear, confirmar ni cancelar envíos.**

---

## 3. Errores

Formato único (lo produce el manejador de excepciones de DRF del proyecto):

```json
{"error": "saldo_insuficiente", "mensaje": "No tienes saldo suficiente para este envío.", "detalles": {"faltan_usd": 80.1}}
```
`detalles` es opcional. `mensaje` está en español y se puede mostrar a la persona.

| HTTP | `error` | Cuándo |
|---|---|---|
| 400 | `datos_invalidos` | Validación del serializer (en `detalles` van los campos) |
| 400 | `token_invalido`, `token_vencido`, `token_usado` | Vinculación de Telegram |
| 401 | `no_autorizado` | Falta el token de acceso o la clave de servicio |
| 401 | `credenciales_invalidas` | Correo o contraseña incorrectos (mismo mensaje en ambos casos) |
| 401 | `token_expirado` | El token de acceso venció: renovar y reintentar una vez |
| 401 | `sesion_expirada` | El token de renovación no existe, venció, fue revocado o ya se usó |
| 403 | `origen_no_permitido` | Falta `X-Requested-With: mandale-pwa` en `/api/auth/*` |
| 403 | `no_vinculado` | Chat de Telegram sin vincular |
| 403 | `prohibido` | El recurso es de otro usuario o el bot intenta una operación |
| 404 | `no_encontrado`, `usuario_no_existe` | |
| 409 | `saldo_insuficiente` | No alcanza el saldo y no se pidió recarga (o la recarga tampoco alcanza). `detalles.faltan_usd` siempre; además `detalles.faltan` y `detalles.moneda` con lo que falta en la moneda de la cuenta de origen (opcionales, ver 7.0) |
| 409 | `falta_proposito` | Riesgo medio: se intenta confirmar sin responder el propósito |
| 409 | `en_pausa` | Riesgo alto: se intenta confirmar antes de `disponible_desde` |
| 409 | `estado_invalido` | Acción no permitida en el estado actual (ej. confirmar algo cancelado) |
| 409 | `clave_repetida_otros_datos` | Misma `clave_idempotencia` con datos distintos |
| 429 | `demasiados_intentos` | Más de 5 intentos de inicio de sesión por minuto desde la misma IP |
| 500 | `error_interno` | Error no controlado. Nunca incluye la traza, montos ni datos de la persona. Bajo `/api`, también las rutas inexistentes responden en JSON (`404 no_encontrado`) |
| 503 | `servicio_no_disponible` | Falla del LLM u otro servicio externo (el cliente usa su respaldo) |

---

## 4. Endpoints generales

**`GET /api/salud`** → `{"ok": true}` (lo usa el healthcheck de Docker).

**`GET /api/catalogos`**
```json
{"paises": [{"codigo": "BO", "nombre": "Bolivia", "moneda_local": "BOB"}],
 "monedas": [{"codigo": "USD", "nombre": "Dólar estadounidense", "decimales": 2, "es_digital": false}],
 "categorias": [{"codigo": "envios", "nombre": "Envíos"}],
 "propositos": ["familia", "compra", "servicio", "trabajo", "inversion", "pedido_por_mensaje"]}
```

---

## 5. Módulo 1: gestión del dinero

Todos cuentan **solo operaciones `completada`**, salvo que se indique.

### 5.1 `GET /api/me/saldo`
```json
{"total_usd": 3105.36,
 "tasa_usada": {"ARS": 1400.0},
 "cuentas": [
   {"moneda": "USD", "tipo": "principal", "saldo": 1941.5, "saldo_usd": 1941.5},
   {"moneda": "ARS", "tipo": "principal", "saldo": 1629400.0, "saldo_usd": 1163.86}
 ]}
```
`saldo_usd` usa la tasa vigente (`v_tasa_vigente`). `total_usd` = suma de `saldo_usd`.

### 5.2 `GET /api/me/resumen?mes=2026-11`
`mes` opcional; por defecto, el último mes con movimientos de la persona (el de su operación completada más reciente, en UTC; si no tiene ninguna, el mes actual). Así la pantalla no sale vacía al empezar un mes.
```json
{"mes": "2026-11", "recibido": 2400.0, "n_recibidos": 2,
 "enviado": 400.0, "n_envios": 2, "gastado": 610.0, "n_gastos": 9,
 "comisiones": 1.0, "ahorro_banco_usd": 41.0}
```
- `recibido` = ingresos; `enviado` = envíos **sin** comisión; `gastado` = gastos; `comisiones` = comisiones de envíos (sección 3.7 del modelo).
- `ahorro_banco_usd` = suma de lo que la persona habría pagado de más usando la referencia bancaria
  (15 USD + 3 % del monto) menos la comisión de Mándale, solo para envíos completados del mes.
  Es una cifra calculada por el backend; el cliente no suma dinero.

### 5.3 `GET /api/me/movimientos`
Parámetros: `desde`, `hasta` (fechas ISO), `tipo`, `categoria`, `limite`, `cursor`. Orden: más reciente primero.
**Solo operaciones `completada`** (lo que movió dinero en el libro mayor). Los envíos en pausa se consultan con `GET /api/envios?estado=pausada` (7.10) y la PWA los muestra como aviso en el inicio ("Tienes un envío en pausa") (`docs/DECISIONES.md` D3).
```json
{"movimientos": [
  {"id": "…", "fecha": "2026-11-25T14:00:00Z", "tipo": "ingreso", "estado": "completada",
   "categoria": "ingresos", "descripcion": "Pago de cliente · Canadá", "contraparte": null,
   "monto_usd": 1200.0, "moneda": "USD", "monto": 1200.0, "alerta": null},
  {"id": "…", "fecha": "2026-11-12T11:02:00Z", "tipo": "gasto", "estado": "completada",
   "categoria": "suscripciones", "descripcion": "Música streaming", "contraparte": "Música streaming",
   "monto_usd": -11.99, "moneda": "USD", "monto": -11.99, "alerta": "cobro_duplicado"},
  {"id": "…", "fecha": "2026-11-05T15:00:00Z", "tipo": "envio", "estado": "completada",
   "categoria": "envios", "descripcion": "Envío a Mamá", "contraparte": "Mamá",
   "contraparte_id": "…", "monto_usd": -200.5, "moneda": "USD", "monto": -200.5,
   "monto_destino": 1392.0, "moneda_destino": "BOB", "ruta": "dolar_digital_qr",
   "operacion_padre_id": null, "alerta": null}
 ],
 "siguiente_cursor": "eyJmZWNoYSI6…"}
```
- `contraparte_id`, `monto_destino`, `moneda_destino` y `ruta` son opcionales para el cliente y solo
  vienen para envíos; el resto de movimientos los devuelve en `null`. `operacion_padre_id` agrupa
  una recarga o conversión con su operación principal. Esta ampliación es aditiva (§0).
- `monto_usd` y `monto` **con signo**: positivo entra, negativo sale. En envíos incluye la comisión (lo que salió del saldo).
- `alerta`: `cobro_duplicado` o `null`.
- **En envíos, `monto` y `moneda` son los de la cuenta de origen (7.0), comisión incluida:** lo que salió de esa cuenta. 200000 ARS a Mamá con comisión de 0,50 USD → `monto` −200700, `moneda` `ARS`. `monto_usd` sigue siendo el equivalente en USD (−143.357143). Los envíos desde USD no cambian (−200.5 USD).
- Las conversiones aparecen como una sola fila con `monto` en la moneda de destino y `descripcion` "Conversión ARS → USD".

### 5.4 `GET /api/me/gasto-por-categoria?mes=2026-11`
```json
{"mes": "2026-11", "total": 1010.0,
 "categorias": [{"categoria": "envios", "total": 400.0}, {"categoria": "arriendo", "total": 320.0},
                {"categoria": "servicios", "total": 140.0}, {"categoria": "compras", "total": 96.0},
                {"categoria": "suscripciones", "total": 54.0}]}
```
Incluye envíos (sin comisión) y gastos; no incluye conversiones ni recargas.
`mes` opcional; por defecto, el último mes con movimientos de la persona (igual que 5.2).

### 5.5 `GET /api/me/por-destinatario?anio=2026`
Parámetro opcional `destinatario` (nombre como lo guardó la persona, sin distinguir mayúsculas, o UUID).
```json
// sin "destinatario": todos
{"anio": 2026, "destinatarios": [
  {"destinatario_id": "…", "nombre": "Mamá", "total_usd": 2200.0, "n_envios": 11, "comisiones_usd": 5.5},
  {"destinatario_id": "…", "nombre": "Carlos", "total_usd": 300.0, "n_envios": 2, "comisiones_usd": 1.0}]}

// con destinatario=Mamá
{"destinatario": "Mamá", "anio": 2026, "total_usd": 2200.0, "n_envios": 11, "comisiones_usd": 5.5}

// si el nombre coincide con varios
{"ambiguo": true, "opciones": ["Carlos", "Carla"]}
```

### 5.6 `GET /api/me/rendimiento`
```json
{"guardado_usd": 500.0, "desde": "2026-03-01", "pesos_usados": 574000.0, "moneda_local": "ARS",
 "valor_hoy_local": 700000.0, "tasa_hoy": 1400.0,
 "diferencia_local": 126000.0, "diferencia_pct": 21.95,
 "supuesto": "pesos sin intereses",
 "serie_tasa": [{"mes": "2026-03", "tasa": 1017.05}, {"mes": "2026-11", "tasa": 1400.0}]}
```
- `guardado_usd` = suma de conversiones a USD desde `desde`; `pesos_usados` = pesos que salieron en esas conversiones.
- `valor_hoy_local` = `guardado_usd × tasa_hoy`. `diferencia_pct` = `(valor_hoy_local / pesos_usados − 1) × 100`.
- `serie_tasa`: tasa de cierre por mes, para el gráfico.

### 5.7 `GET /api/me/alertas`
Alertas de gestión que no son de envíos.
```json
{"alertas": [{"tipo": "cobro_duplicado", "mes": "2026-11", "comercio": "Música streaming",
              "monto": 11.99, "veces": 2, "operaciones": ["…", "…"]}]}
```

### 5.8 Preferencias: `GET /api/me/preferencias` y `PATCH /api/me/preferencias`
```json
{"ocultar_montos_telegram": false, "umbral_alerta_usd": null, "idioma": "es"}
```
`umbral_alerta_usd` es el umbral que configura la persona (sección 7.4).

### 5.9 Dispositivos: `GET /api/me/dispositivos` y `POST /api/me/dispositivos/{id}/revocar`

La PWA envía `X-Dispositivo` (UUID del navegador); el backend guarda su SHA-256 y si es confiable.
La lista solo se expone a la persona, nunca el hash.

```json
{"dispositivos": [
  {"id": "…", "etiqueta": "Chrome en Android", "confiable": true, "actual": true,
   "primer_uso": "2025-10-15T15:00:00Z", "ultimo_uso": "2026-11-28T19:30:00Z"},
  {"id": "…", "etiqueta": "Dispositivo sin nombre", "confiable": false, "actual": false,
   "primer_uso": "2026-11-20T10:00:00Z", "ultimo_uso": "2026-11-20T10:00:00Z"}]}
```

`actual` es `true` cuando el hash de `X-Dispositivo` coincide con esa fila. Revocar no borra el
dispositivo ni sus operaciones: pone `confiable=false`, así que el próximo envío desde ese equipo
suma R4 y pide la confirmación extra. Respuesta: `{"id": "…", "confiable": false}`.
- Solo PWA (`SoloPersona`); el bot no lista ni revoca dispositivos.
- Un `id` de otra persona o inexistente: `404 no_encontrado`.

---

## 6. Destinatarios

**`GET /api/destinatarios`**
```json
{"destinatarios": [
  {"id": "…", "nombre": "Mamá", "pais": "BO", "moneda": "BOB", "relacion": "familia", "metodo": "billetera",
   "identificador": "•••• 4567", "fecha_alta": "2025-12-20T15:00:00Z", "conocido": true, "estado": "activo"}]}
```
`conocido` = tiene al menos un envío completado.

**`POST /api/destinatarios`**
```json
// entrada
{"nombre": "Juan P.", "pais": "PE", "relacion": "otro", "metodo": "cuenta_bancaria",
 "identificador": "19104455667788", "pego_identificador": true}
// salida 201: el destinatario creado (mismo formato que la lista, "conocido": false)
```
- El backend guarda solo el identificador enmascarado y su hash; nunca el valor completo.
- `pego_identificador` se guarda para la señal R9 del primer envío.

---

## 7. Módulo 2: envío seguro

### 7.0 Moneda de origen y cálculo (`docs/PLAN_MULTIMONEDA.md`, DM1 a DM4)

La persona puede pagar desde cualquiera de sus cuentas con el campo **opcional** `moneda_origen`. **Sin `moneda_origen`, el
origen es USD y todo funciona como antes.** Las tasas salen de `v_tasa_vigente` (unidades por 1 USD; USD = 1) y todo se
calcula con `Decimal`:

```
tasa_mercado    = tasa_destino / tasa_origen
tasa_aplicada   = tasa_mercado × (1 − 0,015)   si origen ≠ destino;  tasa_mercado si son iguales (DM4)
monto_destino   = monto_origen × tasa_aplicada        a los decimales de la moneda destino
monto_usd       = monto_origen / tasa_origen          6 decimales
comision_origen = comision_usd × tasa_origen          a los decimales de la moneda origen (DM2)
debito_origen   = monto_origen + comision_origen
cambio_usd      = monto_usd × (1 − tasa_aplicada / tasa_mercado)   2 decimales, mitad hacia arriba (ROUND_HALF_UP)
costo_total_usd = comision_usd + cambio_usd                         2 decimales; suma exacta de lo que se muestra
```
- El margen se aplica **una sola vez**. `monto_destino` se calcula con la tasa sin redondear; `tasa_aplicada` se informa
  con 6 decimales solo como referencia.
- Modo `recibe`: `monto_origen = monto_destino / tasa_aplicada`, redondeado **hacia arriba** a los decimales de la moneda origen.
- El destinatario recibe en la moneda de su país (DM3). La recarga solo existe con origen USD (DM1).
- El riesgo, el resumen y el gasto por destinatario siguen usando `monto_usd`.

| Caso (ruta QR, comisión 0,50 USD) | Paga | Llega | Débito | `monto_usd` | `costo_total_usd` |
|---|---|---|---|---|---|
| USD → BOB, 200 USD | 200 USD | 1371.12 BOB | 200.50 USD | 200.000000 | 3.50 |
| ARS → BOB, 200000 ARS | 200000 ARS | 979.37 BOB | 200700 ARS | 142.857143 | 2.64 |
| ARS → ARS, 100000 ARS | 100000 ARS | 100000 ARS | 100700 ARS | 71.428571 | 0.50 |
| COP → BOB, 800000 COP | 800000 COP | 1371.12 BOB | 802000 COP | 200.000000 | 3.50 |

Tasas de los casos: ARS 1400, BOB 6.96, COP 4000.

### 7.1 Flujo y estados

```
cotizar ──▶ evaluar ──▶ [operación "pendiente" + evaluación]
                          │
          nivel bajo ─────┼──▶ confirmar ──▶ completada
                          │
          nivel medio ────┼──▶ proposito ──▶ (se recalcula)
                          │        └─ sigue medio/bajo ─▶ confirmar ─▶ completada
                          │        └─ pasa a alto ──────▶ (camino alto)
                          │
          nivel alto ─────┴──▶ esperar ──▶ pausada (15 min) ──▶ confirmar ──▶ completada
                               parcial ──▶ envío parcial completado + resto pausado
                               cancelar ─▶ cancelada

En cualquier estado pendiente o pausada: cancelar ─▶ cancelada
```

| Estado | Significado |
|---|---|
| `pendiente` | Evaluada, esperando la decisión de la persona. **No ha movido plata** |
| `pausada` | Riesgo alto y la persona eligió esperar. `disponible_desde` = fin de la pausa |
| `completada` | Ejecutada: se generaron los asientos |
| `cancelada` | La persona canceló |
| `fallida` | Error al ejecutar (ej. saldo cambió entre evaluar y confirmar) |

Una operación `pendiente` que no se confirma en 30 minutos se considera vencida: confirmar devuelve `409 estado_invalido` y hay que volver a evaluar.

### 7.2 `POST /api/envios/cotizar`
No crea nada. Calcula rutas, costos y si hace falta recargar.
```json
// entrada
{"destinatario_id": "…", "monto": 200, "modo": "envia", "moneda_origen": "USD"}
// "modo": "envia" = monto que sale, en la moneda de origen; "recibe" = monto en la moneda del destinatario
// "moneda_origen" (opcional, por defecto "USD"): cuenta desde la que se paga. Si la persona no tiene esa cuenta: 400 datos_invalidos

// salida 200 (200 USD a Mamá; BOB 6.96)
{"monto_usd": 200.0, "moneda_destino": "BOB", "tasa": 6.8556,
 "moneda_origen": "USD", "tasa_mercado": 6.96, "tasa_aplicada": 6.8556,
 "costo_total_usd": {"total": 3.5, "comision_usd": 0.5, "cambio_usd": 3.0},
 "rutas": [
   {"ruta": "dolar_digital_qr", "comision_usd": 0.5, "monto_destino": 1371.12, "llega_en": "minutos", "recomendada": true,
    "total_debitado_usd": 200.5, "comision_origen": 0.5, "debito_origen": 200.5, "costo_total_usd": 3.5, "ahorro_banco_usd": 17.5},
   {"ruta": "transferencia_bancaria", "comision_usd": 4.0, "monto_destino": 1371.12, "llega_en": "1 día", "recomendada": false,
    "total_debitado_usd": 204.0, "comision_origen": 4.0, "debito_origen": 204.0, "costo_total_usd": 7.0, "ahorro_banco_usd": 14.0}],
 "saldo_usd": 120.4, "saldo_origen": 120.4,
 "recarga": {"necesaria": true, "usd": 80.1, "desde_moneda": "ARS", "monto_local": 112140.0, "tasa": 1400.0},
 "referencia_banco_tradicional": {"costo_usd": 21.0, "llega_en": "2 a 3 días", "supuesto": true}}
```
- Rutas y comisiones salen del proveedor simulado (capa adaptadora). `referencia_banco_tradicional` es un supuesto del prototipo.
- `ahorro_banco_usd` (por ruta, opcional) = `referencia_banco_tradicional.costo_usd − costo_total_usd` de la ruta, mínimo 0. Lo calcula el backend: la PWA lo muestra sin restar nada. `resumen.ahorro_banco_usd` (7.3, 7.9) usa la misma regla.
- `total_debitado_usd` (por ruta) = `monto_usd + comision_usd`, el débito expresado en USD. Con origen USD es igual a
  `debito_origen`; con otro origen, `debito_origen` es lo que sale de la cuenta (en su moneda).
- `tasa` (campo existente) = `tasa_aplicada`: unidades de la moneda destino por cada unidad de la moneda de origen, ya con el margen.
- **Campos nuevos, todos opcionales** (7.0): `moneda_origen`, `tasa_mercado`, `tasa_aplicada`, `costo_total_usd` (con su
  desglose `comision_usd` y `cambio_usd`, para la ruta recomendada), `saldo_origen` (saldo de la cuenta de origen) y, por
  ruta, `comision_origen` y `debito_origen` en la moneda de origen.
- `recarga.usd` = lo que falta para cubrir monto + comisión de la ruta recomendada. Solo con origen USD (DM1); con otro
  origen, `recarga.necesaria` es `false`.
- `recarga.monto_local` lleva el margen de cambio de 1,5 % (DM5), igual que una conversión (7.11):
  `monto_local = recarga.usd × tasa / (1 − 0,015)`, redondeado hacia arriba a los decimales de la moneda local.

### 7.3 `POST /api/envios/evaluar`
Crea la operación en estado `pendiente` y su `evaluacion_riesgo`. No mueve plata.
```json
// entrada
{"destinatario_id": "…", "monto_usd": 800, "ruta": "dolar_digital_qr", "recargar": false,
 "mensaje": "Para la medicina",
 "senales": {"pego_cuenta": true, "cambios_pestana": 3},
 "clave_idempotencia": "5b6f…"}

// salida 201
{"operacion_id": "…", "estado": "pendiente",
 "riesgo": {
   "evaluacion_id": "…", "puntaje": 85, "nivel": "alto",
   "senales": ["Agregaste a esta persona hace 4 minutos.",
               "Es 4 veces lo que sueles enviar (200 USD).",
               "Saliste y volviste a la app 3 veces durante el envío.",
               "Pegaste el número de cuenta en vez de elegir un contacto."],
   "pedir_proposito": false,
   "opciones": ["cancelar", "esperar", "parcial"],
   "monto_parcial_max_usd": 100.0},
 "resumen": {"monto_usd": 800.0, "comision_usd": 0.5, "total_debitado_usd": 800.5,
             "monto_destino": 2960.0, "moneda_destino": "PEN", "recarga_usd": 0.0},
 "clave_idempotencia": "5b6f…"}
```
- **Campos nuevos opcionales** (7.0). Entrada: `moneda_origen` y `monto_origen` (monto en esa moneda); si llega solo
  `monto_usd`, el origen es USD, como antes. La idempotencia compara también `moneda_origen`. En `resumen`:
  `moneda_origen`, `monto_origen`, `debito_origen` y `costo_total_usd`. `monto_usd` sigue siendo el equivalente en USD
  y es el que usa el motor de riesgo.
- `senales` del frontend: `pego_cuenta` (evento de pegar en el campo de cuenta) y `cambios_pestana` (cambios de visibilidad desde que se abrió "Enviar").
- `dispositivo` sale del encabezado `X-Dispositivo`.
- `riesgo.opciones` según nivel: bajo → `["confirmar", "cancelar"]`; medio → `["responder_proposito", "cancelar"]`; alto → `["cancelar", "esperar", "parcial"]`.
- `monto_parcial_max_usd` = `min(100, promedio de envíos)`; solo en nivel alto.
- Las reglas, puntos y plantillas están en el plan del motor de riesgo (`backend/apps/riesgo/`). Este endpoint solo las expone.

### 7.4 `POST /api/envios/{id}/proposito`
Solo en nivel medio. Recalcula el riesgo (los propósitos `trabajo`, `inversion` y `pedido_por_mensaje` suman 30 puntos).
```json
// entrada
{"proposito": "familia"}
// salida 200: mismo formato que "riesgo" en 7.3, con el nuevo nivel
{"evaluacion_id": "…", "puntaje": 60, "nivel": "medio", "senales": ["…"], "pedir_proposito": false,
 "opciones": ["confirmar", "cancelar"]}
```

### 7.5 `POST /api/envios/{id}/confirmar`
Ejecuta el envío (y la recarga, si se pidió) en **una sola transacción**.
```json
// entrada
{"clave_idempotencia": "5b6f…"}
// salida 200
{"operacion_id": "…", "estado": "completada", "completada_en": "2026-11-05T15:00:04Z",
 "monto_usd": 200.0, "comision_usd": 0.5, "total_debitado_usd": 200.5,
 "monto_destino": 1392.0, "moneda_destino": "BOB",
 "recarga": {"operacion_id": "…", "usd": 80.1, "monto_local": 112140.0},
 "saldos": {"USD": 0.0, "ARS": 1629400.0}}
```
Errores: `409 falta_proposito`, `409 en_pausa` (con `detalles.disponible_desde`), `409 saldo_insuficiente`, `409 estado_invalido`.
- **Campos nuevos opcionales** (7.0): los mismos de `resumen` en 7.3 (`moneda_origen`, `monto_origen`, `debito_origen`,
  `costo_total_usd`). El débito sale **solo** de la cuenta de `moneda_origen`; `saldos`: todas las cuentas de la persona después del envío.
  Si no alcanza: `409 saldo_insuficiente` con `detalles.faltan` y `detalles.moneda` (además de `faltan_usd`).
- La recarga (`recarga.monto_local`) se debita con el margen de 1,5 % (DM5), igual que en la cotización.
Si la persona tiene Telegram vinculado, el backend envía el aviso "Tu envío fue entregado".

### 7.6 `POST /api/envios/{id}/esperar`
Solo en nivel alto. Pasa a `pausada`.
```json
// salida 200
{"operacion_id": "…", "estado": "pausada", "disponible_desde": "2026-11-27T19:20:00Z"}
```
Cuando se cumple el tiempo, la persona entra al envío y llama a `confirmar`. **Nada se ejecuta solo.**

### 7.7 `POST /api/envios/{id}/parcial`
Solo en nivel alto. Ejecuta ya una parte y deja el resto en pausa.
```json
// entrada
{"monto_usd": 100, "clave_idempotencia": "9a1c…"}
// salida 200
{"parcial": {"operacion_id": "…", "estado": "completada", "monto_usd": 100.0},
 "resto": {"operacion_id": "…", "estado": "pausada", "monto_usd": 700.0, "disponible_desde": "2026-11-27T19:20:00Z"}}
```
- El parcial es una operación nueva con `operacion_padre_id` = la original. La original reduce su monto y queda `pausada`.
- Error `400 datos_invalidos` si `monto_usd` > `monto_parcial_max_usd`.
- **Campos nuevos opcionales** (7.0): `monto_origen` y `moneda_origen` en `parcial` y en `resto`. La entrada no cambia:
  `monto_usd` sigue siendo el límite en USD; la parte se cobra en la moneda de origen.

### 7.8 `POST /api/envios/{id}/cancelar`
```json
// salida 200
{"operacion_id": "…", "estado": "cancelada", "estafa_evitada": true, "monto_protegido_usd": 800.0}
```
`estafa_evitada` = la evaluación era de nivel alto o medio. Se registra `decision = cancelo`.

### 7.9 `GET /api/envios/{id}`
Estado actual, resumen y última evaluación (mismo formato que 7.3 con `estado` actualizado). Sirve para retomar una pausa.
Incluye en `resumen` los campos opcionales de 7.3 (`moneda_origen`, `monto_origen`, `debito_origen`, `costo_total_usd`).
Campos opcionales nuevos: `creado_en` (cuándo se cotizó y evaluó) y, solo en `pendiente`, `vence_en` (`creado_en` + 30 min, §7.1). Así la PWA no guarda nada del envío en el navegador.
Incluye `clave_idempotencia` para que la persona pueda confirmar la operación desde otro dispositivo
sin depender del `localStorage` del navegador donde la creó.

### 7.10 `GET /api/envios?estado=pausada` (PWA o bot)
Autenticación: JWT de la persona (PWA) o clave de servicio + `X-Chat-Id` vinculado (bot). Solo lectura.
```json
// salida 200
{"resultados": [
  {"id": "…", "destinatario": {"id": "…", "alias": "Carlos"},
   "monto_origen": 300.0, "moneda_origen": "USD", "nivel": "alto",
   "disponible_desde": "2026-11-28T19:45:00Z", "creado_en": "2026-11-28T19:30:00Z"}
]}
```
- En el MVP solo se admite `estado=pausada`; otro valor o sin `estado`: `400 datos_invalidos`.
- Orden: `creado_en` descendente. Sin paginación (una persona tiene pocos envíos en pausa).
- `nivel` es el de la evaluación más reciente de la operación.


### 7.11 Convertir entre mis cuentas (PWA) — `docs/PLAN_MULTIMONEDA.md` M7, DM5 y DM6

Solo la PWA (JWT); el bot recibe `403 prohibido`. Sin evaluación de riesgo: el dinero no sale de la persona. Todos los
campos son nuevos.

**`POST /api/conversiones/cotizar`** (no guarda nada)
```json
// entrada
{"desde": "COP", "hacia": "ARS", "monto": 5000}
// salida 200
{"desde": "COP", "hacia": "ARS", "monto_origen": 5000, "monto_destino": 1723.75,
 "tasa_mercado": 0.35, "tasa_aplicada": 0.34475, "monto_usd": 1.25, "cambio_usd": 0.02,
 "saldo_origen": 20000, "minimo_origen": 4000}
```

**`POST /api/conversiones`** (lo mismo + `clave_idempotencia`)
```json
// entrada
{"desde": "ARS", "hacia": "USD", "monto": 140000, "clave_idempotencia": "…"}
// salida 201
{"operacion_id": "…", "desde": "ARS", "hacia": "USD", "monto_origen": 140000, "monto_destino": 98.5,
 "tasa_mercado": 0.000714, "tasa_aplicada": 0.000704, "monto_usd": 100.0, "cambio_usd": 1.5,
 "saldos": {"ARS": 1489400.0, "USD": 2040.0}}
```
- **Cálculo:** el de 7.0, sin comisión fija: el costo es solo el margen (`cambio_usd`). `monto` está en la moneda `desde`.
  `tasa_aplicada` son unidades de `hacia` por 1 unidad de `desde` (6 decimales, referencia); `monto_destino` se calcula
  con la tasa sin redondear.
- **Mínimo (DM6):** el equivalente a 1 USD en la moneda de origen (`minimo_origen`, hacia arriba). Menos →
  `400 datos_invalidos` con `detalles.minimo_origen` y `detalles.moneda`.
- **Monedas:** `desde` y `hacia` distintas y del catálogo; la persona debe tener la cuenta `desde` (si no, `400`, sin
  crear cuentas). La cuenta `hacia` se crea si no existe.
- **Contabilidad:** una operación `conversion` (categoría `conversiones`) con dos asientos: −`monto_origen` en la cuenta
  de origen y +`monto_destino` en la de destino. Aparece en `GET /api/me/movimientos`; de la moneda local a USD, entra en
  `GET /api/me/rendimiento`.
- **Idempotencia:** misma `clave_idempotencia` con los mismos datos (`desde`, `hacia`, `monto`) → la misma operación
  (`201` con el mismo `operacion_id`); con otros datos → `409 clave_repetida_otros_datos`.
- Errores: `400 datos_invalidos`, `409 saldo_insuficiente` (con `detalles.faltan`, `detalles.moneda` y
  `detalles.faltan_usd`), `409 clave_repetida_otros_datos`.

| Caso (ARS 1400, COP 4000) | Paga | Recibe | `tasa_aplicada` | `monto_usd` | `cambio_usd` |
|---|---|---|---|---|---|
| 5000 COP → ARS | 5000 COP | 1723.75 ARS | 0.34475 | 1.25 | 0.02 |
| 140000 ARS → USD | 140000 ARS | 98.50 USD | 0.000704 | 100 | 1.50 |
| 100 USD → ARS | 100 USD | 137900 ARS | 1379 | 100 | 1.50 |
| 3000 COP → ARS | — | — | — | 0.75 | `400`: el mínimo es 4000 COP |
---

## 8. Telegram

### 8.1 `POST /api/telegram/vincular` (PWA)
```json
// salida 201
{"enlace": "https://t.me/MandaleBot?start=Q2xhdmVVbmljYQ", "expira_en": "2026-11-27T19:15:00Z"}
```
Token aleatorio, de un solo uso, válido 10 minutos. Se guarda solo su hash.

### 8.2 `GET /api/telegram/estado` (PWA)
```json
{"vinculado": true, "desde": "2026-11-27T19:06:00Z"}
```

### 8.3 `POST /api/telegram/confirmar` (bot, solo clave de servicio)
```json
// entrada
{"token": "Q2xhdmVVbmljYQ", "chat_id": 123456789}
// salida 200
{"vinculado": true, "nombre": "Valeria"}
```
Errores: `400 token_invalido | token_vencido | token_usado`.
Una persona tiene como máximo un chat activo: **vincular un chat nuevo desactiva el anterior** en la misma transacción (`docs/DECISIONES.md` D4).

### 8.4 `POST /api/telegram/desvincular` (bot o PWA)
```json
{"desvinculado": true}
```

### 8.5 Avisos (interno, no es endpoint)
El backend llama a la API de Telegram (`sendMessage`) si hay vínculo activo. Cada aviso se registra en `notificacion` y respeta `ocultar_montos_telegram`.

| `tipo` | Cuándo | Plantilla |
|---|---|---|
| `envio_entregado` | Un envío se completa | *"Tu envío a {destinatario} fue entregado: recibió {monto_destino} {moneda}."* |
| `cuota_por_vencer` | El día anterior al vencimiento de una cuota (lo dispara el cierre diario, fase C5) | *"Tu cuota {n} de {plazo} ({monto}) vence mañana."*, más "Se debita sola de tu cuenta." o "Págala desde la app." |
| `rescate_disponible` | Un rescate se liquida | *"Tu rescate de {fondo} ya está disponible: {monto} en tu cuenta."* |

El bot también consulta, solo lectura: `/credito` (próxima cuota, mora y saldo de capital, con `GET /api/creditos`) e `/inversiones` (posiciones y órdenes en curso, con `GET /api/me/inversiones`). Para pagar, invertir o rescatar remite a la app.

---

## 9. IA

### 9.1 `POST /api/ia/interpretar` (bot o PWA)
El LLM **solo** elige herramienta y parámetros. No calcula cifras.
```json
// entrada
{"texto": "¿Cuánto le mandé a mi mamá este año?"}
// salida 200
{"herramienta": "por_destinatario", "parametros": {"destinatario": "Mamá", "anio": 2026}}
// no entendió
{"herramienta": null}
```
| `herramienta` | Endpoint que el bot llama después | Parámetros |
|---|---|---|
| `resumen_mes` | `GET /api/me/resumen` | `mes` |
| `saldo` | `GET /api/me/saldo` | — |
| `movimientos` | `GET /api/me/movimientos` | `limite`, `categoria` |
| `rendimiento` | `GET /api/me/rendimiento` | — |
| `por_destinatario` | `GET /api/me/por-destinatario` | `destinatario`, `anio` |
| `credito_perfil` | `GET /api/credito/perfil` (§13) | — |
| `simular_credito` | `POST /api/credito/simular` (§13; solo la PWA) | `monto`, `plazo_meses` (solo si los dijo la persona) |
| `mis_creditos` | `GET /api/creditos` (§13) | — |
| `fondos` | `GET /api/fondos` (§14) | — |
| `mis_inversiones` | `GET /api/me/inversiones` (§14) | — |

Error `503 servicio_no_disponible` si el LLM falla; el bot responde con la sugerencia de comandos.
La PWA lo usa en el chat del asistente con el mismo formato: después llama al endpoint de la tabla y arma la respuesta con esas cifras.

### 9.2 `POST /api/ia/analizar-estafa` (bot o PWA)
```json
// entrada
{"texto": "¡Felicitaciones! Quedaste seleccionada… paga hoy 200 USD…"}
// salida 200
{"veredicto": "probable_estafa", "tipo": "falso_reclutador", "fuente": "local",
 "senales": ["Piden un pago para seguir en el proceso",
             "Presión: 'hoy' y 'más candidatos esperando'",
             "Te seleccionan sin una entrevista formal"],
 "que_hacer": "Busca la empresa en su web oficial y llámala desde un número que encuentres tú. No pagues ni compartas datos."}
```
- `veredicto`: `probable_estafa | dudoso | sin_senales`.
- `tipo`: valores de `reporte_fraude.tipo_estafa` o `null`.
- El texto analizado **no se guarda**.
- `fuente`: `gemini` o `local`. Si el LLM no responde, se devuelve la regla local con las mismas
  señales en vez de un 503; la UI no necesita un mensaje de respaldo para este caso.
- El texto analizado **no se guarda**.

---

### 9.3 `POST /api/ia/interpretar-envio` (PWA con JWT)

Prepara un borrador editable a partir de un mensaje recibido. Entrada: `{"texto": "Envíame 450 mil pesos a Colombia, mi llave es @maria"}` (1 a 4000 caracteres).

```json
{"datos":{"monto":450000,"moneda":"COP","pais":"CO","nombre":null,"clave":"@maria","proposito":null,"moneda_pago":null},
 "senal":null,"fuente":"local","respuesta":null}
```

`moneda_pago` (opcional, campo nuevo): la cuenta desde la que se paga, que la PWA usa como `moneda_origen` en §7.2. Solo
puede ser una moneda en la que la persona tiene cuenta y que nombró en el mensaje; si no, `null` (origen USD, como antes).

Los campos desconocidos son nulos. `fuente` es `gemini` o `local` (respaldo de reglas). La señal opcional incluye `nivel`, `tipo`, `explicacion` y `pregunta`. El mensaje solo se procesa en la petición. La interpretación no registra destinatarios ni operaciones. El usuario revisa los datos antes de cotizar y confirmar mediante §6–7.

### 9.4 `POST /api/ia/asistente` (PWA con JWT)

Chat del asistente de la app. Recibe la conversación y el borrador en curso; responde y propone **una** acción.
- **Contexto de la cuenta**, que agrega el backend **sin cifras**: nombre, contactos, Telegram, si tiene perfil verificado, el perfil inversor, si el crédito está al día, en mora o no existe, y si tiene inversiones.
- **Datos del producto**: países, rutas, comisiones, pausas, conceptos de crédito y fondos con su riesgo y costos.
```json
// entrada (hasta 40 mensajes; se usan los últimos 12; el último es de la persona)
{"mensajes": [{"rol": "persona", "texto": "quiero enviar 200 mil a mama"},
              {"rol": "asistente", "texto": "¿El monto es en dólares (USD) o en BOB?"},
              {"rol": "persona", "texto": "son 300 soles para Carlos"}],
 "borrador": {"monto": 200000, "moneda": null, "pais": "BO", "destinatario_id": "…", "nombre": "Mamá",
              "clave": null, "proposito": null, "moneda_pago": null}}

// salida 200
{"respuesta": "Perfecto, actualizo el envío para Carlos.",
 "accion": {"tipo": "envio"},
 "borrador": {"monto": 300.0, "moneda": "PEN", "pais": "PE", "destinatario_id": "…", "nombre": "Carlos",
              "clave": null, "proposito": null, "moneda_pago": null},
 "faltan": [], "opciones": [], "senal": null, "fuente": "gemini"}
```
- `accion.tipo`:
  - `consulta`: lleva `herramienta` y `parametros` de §9.1. La app pide las cifras al endpoint correspondiente y las muestra. En `simular_credito`, la app muestra la simulación y ofrece "Revisar en Crédito" (`/credito?monto=&plazo=`, precargado); no se pide nada.
  - `envio`: lleva `borrador`, `faltan` y `opciones`.
  - `pantalla`: lleva `pantalla`, que es `inicio | enviar | historial | dinero | seguridad | ajustes | credito | inversiones`.
  - `inversion`: borrador de orden en `accion.inversion` = `{fondo, nombre, tipo: "suscripcion" | "rescate", monto, fuera_de_perfil}`.
    - El fondo tiene que existir y `monto` va solo si la persona lo escribió; si no, es `null`.
    - Con `fuera_de_perfil: true`, la respuesta advierte el riesgo.
    - La app abre Inversiones precargada (`/inversiones?fondo=&tipo=&monto=`) y la persona confirma ahí, con la advertencia de perfil de §14.
    - Si el fondo no existe, la acción pasa a `pantalla: inversiones`.
  - `estafa`: lleva `texto`, que es el mensaje pegado o `null`. La app lo analiza con §9.2.
  - `ninguna`.
- `borrador`: lo valida el backend, nunca la IA.
  - `destinatario_id` solo puede ser un contacto de la persona.
  - `moneda` tiene que ser USD o la moneda del país destino, y la persona tiene que haberla nombrado; nunca se supone.
  - Una moneda local fija el país: "es en COP" cambia a Colombia y busca de nuevo el contacto.
  - Una `clave` nueva tiene que aparecer literalmente en lo que escribió la persona.
  - `moneda_pago` (opcional, campo nuevo): la cuenta desde la que se paga (§9.3). Solo una moneda en la que la persona
    tiene cuenta y que nombró; una moneda sin cuenta se pregunta, nunca se supone. Con `moneda_pago`, el monto puede
    estar en esa moneda: "Mándale 200 mil pesos argentinos a mi mamá" → `monto` 200000, `moneda` `ARS`,
    `moneda_pago` `ARS`, `pais` `BO`.
- `faltan`: los datos que faltan, en orden (`monto`, `destinatario`, `pais`, `moneda`). Si hay alguno, `respuesta` pregunta solo el primero.
- `opciones`: los contactos posibles cuando el nombre es ambiguo.
- `senal`: las señales de estafa que las reglas encuentran en el pedido.
- La IA no cita cifras de la cuenta. Si `respuesta` trae un número que no dijo la persona ni sale de los datos del producto, se descarta.
- Con un borrador completo (`faltan: []`), la app muestra un resumen. Si la persona lo acepta, abre el formulario de §7, donde ella cotiza y confirma.
- **El asistente nunca cotiza, evalúa ni confirma envíos.** Tampoco guarda la conversación.
- **Tampoco solicita, acepta ni paga créditos, ni suscribe ni rescata fondos.** No recomienda fondos más riesgosos que el perfil inversor ni promete rendimientos.
- Si Gemini no responde, contesta un asistente local de reglas con el mismo formato (`fuente: "local"`).
- Solo la PWA: el bot recibe `403 prohibido`.

## 10. Demo (solo hackatón)

No hay endpoint para reiniciar la demo (`docs/DECISIONES.md` D2). Se reinicia restaurando un respaldo con
`db/herramientas/reiniciar_demo.sh` en el servidor (sección 11).

Tampoco hay endpoint para mover el tiempo. Son comandos del equipo:
- **`python manage.py cerrar_dia [--fecha AAAA-MM-DD [--hasta AAAA-MM-DD]]`**: el cierre diario.
  - Publica el valor cuota, concierta y liquida órdenes, ejecuta los débitos automáticos autorizados, marca la mora y registra el punitorio, vence ofertas y manda los recordatorios de cuota.
  - Es idempotente. El servicio `scheduler` lo corre cada hora.
- **`infra/reloj_demo.sh <fecha y hora con zona> | real`**: el reloj de la demo.
  - Cierra los días hasta esa fecha y arranca `app` y `scheduler` con `RELOJ_DEMO`, así la PWA, el bot y el cierre ven la misma hora.

---

## 11. Quién implementa y quién consume

| Sección | Implementa | Consume |
|---|---|---|
| 2 Autenticación, 3 Errores, 4 Generales | Backend | PWA, bot |
| 5 Gestión del dinero | Backend (consultas y vistas de `db/`) | PWA, bot |
| 6 Destinatarios, 7 Envíos | Backend | PWA |
| 7.3–7.4 Riesgo (lógica) | IA y datos (`backend/apps/riesgo/`) | Backend lo expone |
| 8 Telegram | Backend (endpoints y avisos) | PWA (8.1, 8.2), bot (8.3, 8.4) |
| 9 IA (lógica) | IA y datos (`backend/apps/ia/`) | Bot, PWA (9.2) |

El reinicio de la demo es una tarea de administración (`db/herramientas/reiniciar_demo.sh`), no un endpoint.

## 12. Datos de prueba esperados (semilla de Valeria)

| Llamada | Resultado esperado |
|---|---|
| `GET /api/me/saldo` | USD 1941.5 · ARS 1629400 · total ≈ 3105.36 |
| `GET /api/me/resumen?mes=2026-11` | 2400 (2) recibido · 400 (2) enviado · 610 (9) gastado · 1.0 comisiones |
| `GET /api/me/por-destinatario?anio=2026&destinatario=Mamá` | 2200 en 11 envíos · 5.5 comisiones |
| `GET /api/me/gasto-por-categoria?mes=2026-11` | total 1010 (envíos 400, arriendo 320, servicios 140, compras 96, suscripciones 54) |
| `GET /api/me/rendimiento` | 500 USD por 574000 ARS · valor hoy 700000 · +21.95% |
| `GET /api/me/alertas` | 1 cobro duplicado: Música streaming, 11.99 × 2 |
| Evaluar 200 USD a Mamá | nivel `bajo`, puntaje 0 |
| Evaluar 800 USD a un destinatario nuevo, pegado, 3 cambios de pestaña | nivel `alto` |

Estas cifras son las mismas que verifica `db/tests/test_semilla_valeria.py`, así que backend, bot y frontend se pueden probar contra ellas.

---

## 13. Crédito (fase C1; modelo en `docs/modelo_datos.md` §3.8)

> Diseño acordado en `docs/PLAN_CREDITO_E_INVERSIONES.md`. Implementado en la fase C1 (`backend/apps/credito`).
> Con JWT. Las operaciones son **solo de la PWA**. El bot (con chat vinculado) solo consulta: `GET /api/credito/perfil`, `GET /api/creditos` y `GET /api/creditos/{id}`. **La IA nunca solicita, acepta ni paga.**

| Método y ruta | Entrada | Salida |
|---|---|---|
| `GET /api/credito/perfil` | — | `{categoria, puntaje, moneda, limite, producto, factores: [{factor, puntos, explicacion}], como_mejorar: [..], motivo, cuota_maxima, tarifa, garantia_disponible}`. `limite` 0 = sin oferta; entonces `motivo` = `{codigo, mensaje}` (`mora_vigente`, `sin_capacidad_pago`, `perfil_vencido`, `cuenta_bloqueada`, `sin_ahorro`, `sin_oferta`), si no, `null`. `tarifa` = `{tna, comision_otorgamiento, seguro_mensual, monto_min, plazo_min_meses, plazo_max_meses, garantia}` o `null`. `garantia_disponible` solo en el crédito constructor (saldo USD) |
| `POST /api/credito/simular` | `{monto, plazo_meses}` | `{producto, moneda, monto, plazo_meses, tna, tea, cft, cuota, total_a_pagar, otorgamiento, impuestos, monto_neto, cronograma: [{numero, vencimiento, capital, interes, iva, seguro, total}]}`. No guarda nada |
| `POST /api/credito/ofertas` | `{monto, plazo_meses, clave_idempotencia}` | `201` oferta firme, la misma de `simular` más `{id, estado, vence_en}` (48 h). Misma clave y datos → la misma oferta; otros datos → `409 clave_repetida_otros_datos` |
| `POST /api/credito/ofertas/{id}/aceptar` | `{acepta_terminos: true, clave_idempotencia}` | `201 {credito_id, operacion_id, monto_neto, monto_garantia, saldos}`. Desembolso a la cuenta de la moneda del crédito. Repetir la clave devuelve lo mismo; otra clave sobre una oferta aceptada → `409 estado_invalido` |
| `GET /api/creditos` y `GET /api/creditos/{id}` | — | `{creditos: [..]}` o un crédito: `{id, producto, moneda, monto, plazo_meses, tna, tea, cft, cuota, saldo_capital, estado, debito_automatico, otorgado_en, cancelado_en, monto_garantia, arrepentimiento_hasta, deuda_vencida, punitorio_a_hoy, dias_atraso, tramo_mora, total_para_cancelar, proxima_cuota, cuotas: [{numero, vencimiento, capital, interes, iva, seguro, punitorio, total, pagado, estado, dias_atraso, pagada_en}]}`. `tramo_mora`: `1-30`, `31-60`, `61-90`, `90+` o `null` |
| `POST /api/creditos/{id}/pagar` | `{tipo: "cuota" \| "adelanto" \| "total", monto?, clave_idempotencia}` | `{operacion_id, monto, imputacion: {punitorio, interes, iva, seguro, capital, cuotas, tipo, ..}, saldo_capital, estado, saldos}`. `monto` solo para `adelanto` |
| `POST /api/creditos/{id}/arrepentimiento` | `{clave_idempotencia}` | Igual que `pagar`. Dentro de `dias_arrepentimiento` corridos desde el desembolso y sin pagos: devuelve lo recibido (monto − otorgamiento) y lo cierra sin intereses (`estado: "arrepentido"`) |
| `PATCH /api/creditos/{id}` | `{debito_automatico}` | El crédito actualizado (mismo formato que el detalle) |

**Reglas:**
- **Moneda del crédito**: la de `perfil_financiero.moneda_ingreso`. Es USD solo con ingresos verificados en USD.
- **Categoría**: sale del puntaje (A ≥ 800, B ≥ 650, C ≥ 500, D ≥ 350, E). El comportamiento en la app puede bajarla. Para quedar por encima de la del asesor hacen falta 3 cuotas pagadas a tiempo en Mándale, y sube como mucho un escalón.
- **Límite** = mín(tope de la tarifa, capacidad de pago, escalón).
  - **Ingreso considerado**: mín(ingreso verificado, ingreso observado en la app × 1,1).
  - **Capacidad de pago**: la cuota no puede superar el 30 % del ingreso considerado, descontadas las obligaciones declaradas y las cuotas de otros créditos de Mándale. El límite se calcula al plazo máximo; con un plazo menor, `simular` puede responder `sin_capacidad_pago`.
  - **Escalón**: en la categoría C, o con menos de 6 meses en la app, el primer crédito es el 25 % del tope. Sube un 25 % cada 3 cuotas a tiempo; un atraso de más de 5 días lo reinicia.
- **Sin crédito personal** (categoría D, o sin tarifa en la moneda del ingreso): **crédito constructor** en USD hasta el 90 % del saldo USD. Al aceptar, la garantía (monto ÷ 0,9) pasa a la cuenta USD de `ahorro` y vuelve a la principal cuando se cancela.
- **Imputación de cada pago**, en este orden: punitorio → interés → IVA → seguro → capital.
  - `cuota`: la cuota impaga más antigua, completa.
  - `adelanto`: primero lo vencido y el resto a capital. Las cuotas que quedan se recalculan, con el mismo plazo y una cuota menor.
  - `total`: lo vencido completo, la cuota en curso con el interés de los días transcurridos y del resto solo el capital, sin penalidad.
- **Punitorio**: capital vencido × TNA × `factor_punitorio` ÷ 365 por día de atraso. Una cuota está vencida desde el día siguiente a su vencimiento.
- **Tope de tasa** (`parametro_pais_credito.tope_tea`): se compara con la TEA más las comisiones. El seguro y los impuestos no cuentan.

**Errores** (formato de §3):
- `409 sin_capacidad_pago`, `409 supera_limite` (`detalles.limite`), `409 tope_tasa_pais`
- `409 mora_vigente`, `409 oferta_vencida`, `409 fuera_de_plazo`, `409 estado_invalido`, `409 clave_repetida_otros_datos`, `409 saldo_insuficiente`
- `400 debe_aceptar_terminos`, `400 datos_invalidos` (plazo o monto fuera de la tarifa; adelanto que no cubre lo vencido o que cancela todo)
- `404 no_encontrado`: sin perfil verificado, o el crédito o la oferta son de otra persona

## 14. Inversiones (fase C2; modelo en `docs/modelo_datos.md` §3.9)

> Implementado en la fase C2 (`backend/apps/inversiones`). Con JWT. Las órdenes son **solo de la PWA**. El bot (con chat vinculado) solo consulta: `GET /api/fondos`, `GET /api/fondos/{codigo}/serie` y `GET /api/me/inversiones`. **La IA nunca suscribe ni rescata.**

| Método y ruta | Entrada | Salida |
|---|---|---|
| `GET /api/fondos` | — | `{perfil_inversor, fondos: [{codigo, nombre, tipo, moneda, riesgo, perfil_minimo, descripcion, honorarios_anual, comision_suscripcion, comision_rescate, dias_rescate_penalizado, dias_liquidacion, hora_corte, zona_horaria, minimo, valor_cuota, fecha, fuente, rendimiento_30d, rendimiento_1a, compatible_con_perfil}]}`. `valor_cuota` y `fecha` son los del último valor publicado. Rendimientos como fracción (`0.0098` = 0,98 %). `compatible_con_perfil` es `null` sin perfil verificado |
| `GET /api/fondos/{codigo}/serie?desde=AAAA-MM-DD` | — | `{fondo, serie: [{fecha, valor}]}`. Por defecto, el último año |
| `POST /api/inversiones/simular` | `{fondo, tipo, monto? \| cuotapartes? \| total?}` | `{fondo, tipo, monto_estimado, comision, fecha_concertacion, fecha_liquidacion, cuotapartes_estimadas, valor_cuota_referencia, fecha_valor_referencia, aviso}`. No guarda nada |
| `POST /api/inversiones/ordenes` | `{fondo, tipo: "suscripcion" \| "rescate", monto? \| cuotapartes? \| total?, acepta_riesgo?, clave_idempotencia}` | `201 {orden_id, fondo, tipo, estado, monto, cuotapartes, valor_cuota, comision, solicitada_en, fecha_concertacion, fecha_liquidacion, operacion_id}`. Al crearla, `estado` es `pendiente` y `valor_cuota` es `null` |
| `GET /api/me/inversiones` | — | `{posiciones: [{fondo, nombre, cuotapartes, valor_cuota, fecha_valor, valorizacion, costo, ganancia, ganancia_pct, disponible}], ordenes_pendientes: [orden], total_usd, por_liquidar_usd, aviso}`. `ordenes_pendientes` incluye las `pendiente` y las `concertada` |

**Entrada:** la suscripción va con `monto` en USD. El rescate va con **uno solo** de `monto` (se pasa a cuotapartes con el último valor publicado), `cuotapartes` o `total: true`.

**Reglas:**
- **Calendario**: los fondos operan con los días hábiles de Argentina (feriados de Nager.Date) y en la hora de Buenos Aires.
- **Horario de corte**: una orden pedida antes del corte en un día hábil se concierta ese día. Si no, se concierta el siguiente día hábil. La liquidación es T+`dias_liquidacion` días hábiles después de la concertación.
- **Precio**: la persona no conoce el valor cuota al pedir. El del día se publica al cierre (18:00 de Buenos Aires) y recién entonces se asigna a la orden.
  - Sigue la mediana de la variación de los fondos reales de su categoría en ArgentinaDatos, con `fuente: "argentinadatos"`.
  - Sin red o sin datos nuevos, usa un modelo determinista, con `fuente: "modelo"`.
- **Suscripción**:
  - El efectivo (monto + comisión de suscripción) sale de la cuenta USD al pedir.
  - Las cuotapartes = monto ÷ valor cuota, fijadas al concertar.
  - Las cuotapartes pasan a la posición al liquidar.
- **Rescate**:
  - Las cuotapartes se reservan al pedir y se restan de la posición al concertar.
  - El valor bruto = cuotapartes × valor cuota.
  - El efectivo (bruto − comisión) entra a la cuenta USD al liquidar. Mientras tanto se informa en `por_liquidar_usd`.
- **Comisión de rescate**: `comision_rescate` × el valor de las cuotapartes con menos de `dias_rescate_penalizado` días. Se rescatan primero las más antiguas (FIFO).
- **Costo y ganancia**: costo promedio ponderado. `ganancia` = valorización − costo. Los honorarios ya están descontados del valor cuota.
- **Fondo fuera del perfil inversor**: la suscripción exige `acepta_riesgo: true`. El asistente no recomienda fondos fuera del perfil.
- **Procesamiento**:
  - Concertar y liquidar no son decisiones: es el calendario del fondo.
  - Se procesa al consultar `GET /api/me/inversiones`, al crear una orden y con `python manage.py publicar_valores_cuota` (que usará el cierre diario de la fase C5).

**Errores** (formato de §3):
- `409 perfil_no_compatible`, `409 posicion_insuficiente` (`detalles.disponible`), `409 saldo_insuficiente`, `409 clave_repetida_otros_datos`
- `400 bajo_minimo` (`detalles.minimo`), `400 datos_invalidos`
- `404 no_encontrado` (fondo inexistente)

## 15. Datos de prueba esperados: personas de crédito e inversiones

Semilla de `ml/personas_credito.py` (contraseña común: `DEMO_PASSWORD`). Valeria conserva las cifras de §12.

| Persona | Perfil del asesor | Esperado |
|---|---|---|
| `valeria@demo.mandale.test` | B · USD 2.400 · moderado | Límite **US$ 2.000** (tope B; la capacidad da ≈ US$ 7.300) |
| `jorge@demo.mandale.test` | C · ARS 550.000 · conservador · 4 meses en la app | Límite **250.000 ARS** (escalón: 25 % de 1.000.000) |
| `rosa@demo.mandale.test` | D · BOB 1.250 (remesas) · conservador | Sin crédito personal. Crédito constructor en USD: límite **US$ 216** (90 % de su saldo de 240 USD). Al desembolso se descuenta el ITF de Bolivia (0,30 %) |
| `martin@demo.mandale.test` | C · COP 3.000.000 · moderado | Crédito de 700.000 COP a 6 meses. TEA 24,3597 % y CFT 27,6049 %. Cuota 1: 124.966,09. Cuotas 1–2 pagadas, cuota 3 vencida desde el 18 de noviembre de 2026. Saldo de capital 475.091,55. Estado `en_mora`: no puede pedir otro crédito |

**Valores cuota**: 262 o 263 días hábiles por fondo, entre el 26–27 de noviembre de 2025 y el 27 de noviembre de 2026, con base 1,000000.
- **Fuente**: más del 60 % de los días sigue la variación real de su categoría (`fuente = 'argentinadatos'`).
- **Variación en el año**: Liquidez ≈ +1,0 %, Renta Fija ≈ +2,5 %, Acciones ≈ −29 %.
