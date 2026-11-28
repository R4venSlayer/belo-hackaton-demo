# Plan de trabajo para agente de IA: bot de Telegram de Mándale

> Instrucciones para un agente de programación (Claude Code, Cursor, Codex u otro).
> Léelo completo antes de escribir código. Trabaja por hitos, en orden, y no pases
> al siguiente hasta cumplir los criterios de aceptación del actual.

---

## 0. Contexto

Mándale es un prototipo de hackatón (reto "Plata sin fronteras" de Belo): una PWA para
gestionar y enviar plata entre países de Latinoamérica, con antifraude. Todos los datos
son **simulados**. No existen usuarios ni cuentas reales.

El bot de Telegram es un **canal de solo consulta**:
- Muestra información de la cuenta vinculada (resumen, saldo, movimientos, rendimiento).
- Analiza mensajes sospechosos que la persona reenvía ("¿esto es estafa?").
- Envía avisos (por ejemplo, "Tu envío fue entregado").

**El bot NUNCA mueve plata, nunca pide códigos ni contraseñas y nunca muestra datos de un chat no vinculado.**

---

## 1. Reglas para el agente

1. **No inventes endpoints ni campos.** Usa solo los contratos de la sección 5. Si necesitas algo que no está, detente y deja una nota en `bot/PENDIENTES.md`.
2. **El bot no accede a la base de datos.** Todo pasa por la API HTTP del backend.
3. **El LLM no calcula cifras.** Las cifras siempre vienen del backend.
4. **Ningún secreto en el código ni en el repositorio.** Todo por variables de entorno; el ejemplo con valores vacíos es `infra/env/bot.env.example` (`docs/DECISIONES.md` S1).
5. **Modo simulado obligatorio:** con `USE_MOCK=true`, el cliente de API devuelve las respuestas de ejemplo de la sección 5 sin llamar al backend. Así el bot funciona aunque el backend no exista todavía.
6. **No agregues funciones fuera del alcance** (sección 9).
7. **Cada hito termina con:** pruebas pasando (`pytest`), el bot corriendo en local y un commit con un mensaje claro (`feat(bot): ...`).
8. Código en **Python 3.12** (igual que `app`, `docs/DECISIONES.md` D13), asíncrono, con type hints. Textos para el usuario en **español neutro latinoamericano**.

---

## 2. Stack y versiones

- `python-telegram-bot` v21 o superior (API asíncrona, `Application`)
- `httpx` (cliente HTTP asíncrono)
- `pydantic` v2 (modelos de respuesta)
- `python-dotenv`
- `pytest`, `pytest-asyncio`, `respx` (mock de httpx)

Fija las versiones exactas en `bot/requirements.txt`.

---

## 3. Variables de entorno

| Variable | Descripción |
|---|---|
| `TELEGRAM_TOKEN` | Token del bot (de BotFather) |
| `API_URL` | URL base de la API. En Docker: `http://app:8000/api` |
| `SERVICE_KEY` | Secreto compartido con el backend |
| `USE_MOCK` | `true` para usar respuestas de ejemplo |
| `BOT_USERNAME` | Nombre del bot sin `@`, para textos |
| `LOG_LEVEL` | `INFO` por defecto |

Van en `infra/env/bot.env` (solo las recibe el bot; no tiene acceso a la base ni a las claves del backend). `API_URL` la fija `docker-compose.yml`.

---

## 4. Estructura

Paquete `bot/bot/` (`docs/DECISIONES.md` D12), como ya está en el repositorio:

```
bot/
├── Dockerfile
├── requirements.txt
├── PENDIENTES.md
├── bot/                     # paquete: python -m bot
│   ├── __main__.py          # arranque (long polling)
│   ├── config.py            # lee y valida variables de entorno
│   ├── api.py               # cliente del backend (real o simulado según USE_MOCK)
│   ├── mocks.py             # respuestas de ejemplo (sección 5)
│   ├── modelos.py           # modelos pydantic de las respuestas
│   ├── textos.py            # TODAS las plantillas de texto
│   ├── formato.py           # formato de montos y fechas
│   └── handlers/
│       ├── start.py         # /start, vinculación, /desvincular, /ayuda
│       ├── consultas.py     # /resumen, /saldo, /movimientos, /rendimiento + botones
│       ├── estafa.py        # mensajes reenviados y /estafa
│       ├── libre.py         # texto libre → interpretar → consultar
│       └── privacidad.py    # /privacidad
└── tests/
```
Variables: `infra/env/bot.env` (ejemplo en `infra/env/bot.env.example`).

---

## 5. Contratos con el backend

> Resumen para el bot. El contrato completo y vigente es `docs/contratos_api.md`; si hay diferencias, gana ese documento.

Todas las llamadas llevan estos encabezados:

```
X-Service-Key: <SERVICE_KEY>
X-Chat-Id: <chat_id de Telegram>
```

Si el chat no está vinculado, el backend responde `403 {"error": "no_vinculado"}`.
Errores en formato: `{"error": "<codigo>", "mensaje": "<texto>"}`.
Montos como número en USD salvo que se indique la moneda. Fechas en ISO 8601.

### 5.1 Vinculación

`POST /telegram/confirmar`
```json
// entrada
{"token": "a1b2c3", "chat_id": 123456789}
// salida 200
{"vinculado": true, "nombre": "Valeria"}
// errores: 400 token_invalido | 400 token_vencido | 400 token_usado
```

`POST /telegram/desvincular` (solo encabezados)
```json
{"desvinculado": true}
```

### 5.2 Consultas

`GET /me/resumen?mes=2026-11`
```json
{"mes": "2026-11", "recibido": 2400.0, "n_recibidos": 2,
 "enviado": 400.0, "n_envios": 2, "gastado": 610.0, "n_gastos": 9,
 "comisiones": 1.0}
```

`GET /me/saldo`
```json
{"total_usd": 3105.36,
 "cuentas": [{"moneda": "USD", "saldo": 1941.50},
             {"moneda": "ARS", "saldo": 1629400.0, "saldo_usd": 1163.86}]}
```

`GET /me/movimientos?limite=5` (solo operaciones `completada`; los envíos en pausa no aparecen, `docs/DECISIONES.md` D3)
```json
{"movimientos": [
  {"fecha": "2026-11-25", "descripcion": "Pago de cliente · Canadá", "tipo": "ingreso", "monto_usd": 1200.0},
  {"fecha": "2026-11-12", "descripcion": "Música streaming", "tipo": "suscripcion", "monto_usd": -23.98, "alerta": "cobro_duplicado"},
  {"fecha": "2026-11-05", "descripcion": "Mamá · La Paz", "tipo": "envio", "monto_usd": -200.50}
]}
```

`GET /me/rendimiento`
```json
{"guardado_usd": 500.0, "desde": "2026-03-01",
 "valor_hoy_ars": 700000.0, "valor_si_pesos_ars": 574000.0,
 "diferencia_pct": 22.0, "supuesto": "pesos sin intereses"}
```

`GET /me/por-destinatario?anio=2026&destinatario=Mamá`
```json
{"destinatario": "Mamá", "anio": 2026, "total_usd": 2200.0,
 "n_envios": 11, "comisiones_usd": 5.50}
// si hay varios que coinciden:
{"ambiguo": true, "opciones": ["Carlos", "Diego"]}
```

### 5.3 IA (módulos del equipo de datos)

`POST /ia/interpretar`
```json
// entrada
{"texto": "¿Cuánto le mandé a mi mamá este año?"}
// salida
{"herramienta": "por_destinatario", "parametros": {"destinatario": "Mamá", "anio": 2026}}
// si no entiende:
{"herramienta": null}
```
Herramientas posibles: `resumen_mes`, `saldo`, `movimientos`, `rendimiento`, `por_destinatario`.

`POST /ia/analizar-estafa`
```json
// entrada
{"texto": "¡Felicitaciones! Quedaste seleccionada... paga hoy 200 USD..."}
// salida
{"veredicto": "probable_estafa", "tipo": "falso_reclutador",
 "senales": ["Piden un pago para seguir en el proceso",
             "Presión: 'hoy' y 'más candidatos esperando'",
             "Te seleccionan sin una entrevista formal"],
 "que_hacer": "Busca la empresa en su web oficial y llámala desde un número que encuentres tú. No pagues ni compartas datos."}
```
`veredicto` ∈ `probable_estafa | dudoso | sin_senales`.

---

## 6. Hitos

### Hito 1. Esqueleto y arranque
- Estructura de carpetas, `config.py` (falla con mensaje claro si falta `TELEGRAM_TOKEN`), `requirements.txt`, `Dockerfile` (el ejemplo de variables es `infra/env/bot.env.example`).
- `python -m bot` arranca con long polling.
- `/ayuda` lista los comandos.
- Registrar los comandos en Telegram al arrancar (`set_my_commands`): `resumen`, `saldo`, `movimientos`, `rendimiento`, `estafa`, `privacidad`, `desvincular`, `ayuda`.

**Aceptación:** el bot responde `/ayuda` en un chat real; `pytest` corre (aunque haya pocas pruebas).

### Hito 2. Cliente de API y modo simulado
- `api.py` con una interfaz única (`ClienteAPI`) y dos implementaciones: `ClienteReal` (httpx) y `ClienteSimulado` (usa `mocks.py`).
- Se elige según `USE_MOCK`.
- Modelos pydantic para cada respuesta de la sección 5.
- Manejo de errores: `403 no_vinculado` → excepción `NoVinculado`; tiempo de espera o 5xx → `ServicioNoDisponible`.

**Aceptación:** pruebas con `respx` para respuesta correcta, 403 y error de red.

### Hito 3. Comandos de consulta
- `/resumen`, `/saldo`, `/movimientos`, `/rendimiento` con las plantillas de la sección 7.
- Debajo de cada respuesta, botones en línea: `[Saldo] [Movimientos] [Rendimiento]` (con `CallbackQueryHandler`).
- Los movimientos con `alerta: cobro_duplicado` se marcan: "⚠ cobrado 2 veces".
- `NoVinculado` → texto de vincular. `ServicioNoDisponible` → texto de error amable. El bot nunca se cae.

**Aceptación:** con `USE_MOCK=true`, los 4 comandos y los botones funcionan en un chat real; pruebas unitarias de cada plantilla.

### Hito 4. Vinculación
- `/start <token>` → `POST /telegram/confirmar` → "Listo, {nombre}. Ya puedes consultar tu resumen con /resumen."
- `/start` sin token → instrucciones para vincular desde la app.
- Errores de token → mensaje específico (inválido, vencido o ya usado).
- `/desvincular` → pide confirmación con botones `[Sí, desvincular] [Cancelar]` → `POST /telegram/desvincular`.

**Aceptación:** pruebas de los 4 casos de token y del desvínculo.

### Hito 5. "¿Esto es estafa?"
- Se activa con: un mensaje **reenviado** (usar `filters.FORWARDED`) o `/estafa <texto>`, o `/estafa` respondiendo a un mensaje.
- Llama a `/ia/analizar-estafa` y responde con la plantilla según el veredicto.
- Si la IA falla: *"No pude analizar el mensaje ahora. Por si acaso: no pagues ni compartas códigos hasta verificar por otro medio."*
- No requiere cuenta vinculada (proteger también a quien no la tiene).
- No guardar el texto analizado en logs (puede contener datos personales).

**Aceptación:** pruebas con los 3 veredictos y con fallo de la IA.

### Hito 6. Preguntas libres
- Texto que no es comando ni reenviado → `/ia/interpretar`.
- Según `herramienta`, llamar al endpoint de consulta correspondiente y responder con su plantilla.
- `ambiguo: true` → preguntar con botones de opciones.
- `herramienta: null` → texto de "no entendí" con los comandos sugeridos.
- **Las cifras salen solo del backend.**

**Aceptación:** pruebas para cada herramienta, ambigüedad y "no entendí".

### Hito 7. Privacidad
- `/privacidad` → botones `[Mostrar montos] [Ocultar montos]`.
- Con montos ocultos, las cifras se reemplazan por `•••` en todas las respuestas.
- Guardar la preferencia en memoria del proceso por `chat_id` (suficiente para el prototipo; anotar en `PENDIENTES.md` que en producción va al backend).

**Aceptación:** pruebas de formato con y sin montos.

### Hito 8. Avisos (lado backend, coordinar)
- Crear `bot/avisos.py` con una función `enviar_aviso(chat_id, texto)` que use la API HTTP de Telegram (`sendMessage`) con `httpx`, para que el **backend** la importe o copie cuando termine un envío.
- Plantilla: *"Tu envío a {destinatario} fue entregado: recibió {monto_destino}."*

**Aceptación:** prueba con `respx` de la llamada a `sendMessage`.

### Hito 9. Docker y despliegue
- `Dockerfile` ligero (python:3.12-slim), usuario no root, `CMD ["python", "-m", "bot"]`.
- Servicio `bot` para el `docker-compose.yml` del proyecto (ver sección 8).
- Logs con `chat_id` pero **sin** textos de mensajes ni montos.

**Aceptación:** `docker compose up bot` funciona en local con `USE_MOCK=true`.

---

## 7. Plantillas de texto (`textos.py`)

```
AYUDA =
"Hola, soy el bot de Mándale. Puedo darte información de tu cuenta y revisar mensajes sospechosos.
/resumen – tu mes
/saldo – tus saldos
/movimientos – últimos movimientos
/rendimiento – ¿te sirvió ahorrar en dólares?
/estafa – reenvíame un mensaje y te digo si parece estafa
Solo consultas: para mover plata, usa la app."

RESUMEN =
"{mes_nombre}
Recibiste: {recibido} ({n_recibidos} pagos)
Enviaste: {enviado} ({n_envios} envíos)
Gastaste: {gastado} ({n_gastos} cobros)
Comisiones: {comisiones}"

SALDO = "Saldo total aproximado: {total}\n{lineas_por_moneda}"

RENDIMIENTO =
"Guardaste {guardado} en dólares digitales desde {desde}.
Hoy vale {valor_hoy}; en pesos tendrías {valor_si_pesos}.
Diferencia: {diferencia_pct:+.0f}% (comparado con {supuesto})."

POR_DESTINATARIO = "{total} en {n_envios} envíos a {destinatario} en {anio}. Comisiones: {comisiones}."

ESTAFA_PROBABLE =
"⚠ Muy probablemente es una estafa ({tipo_legible}).
Señales:
{senales_en_lista}
Qué hacer: {que_hacer}
Nunca te pediremos códigos ni contraseñas por aquí."

ESTAFA_DUDOSO = "No estoy seguro. Algunas señales a revisar:\n{senales_en_lista}\nVerifica por otro medio antes de pagar."
ESTAFA_SIN_SENALES = "No veo señales típicas de estafa en este mensaje. Igual, si te piden pagar con urgencia, verifica antes."

NO_VINCULADO = "Primero vincula tu cuenta desde la app: Ajustes → Vincular Telegram."
NO_ENTENDI = "No pude responder eso. Prueba con /resumen, /saldo, /movimientos o /rendimiento."
ERROR_SERVICIO = "No pude consultar tus datos ahora. Intenta en un momento."
VINCULADO_OK = "Listo, {nombre}. Ya puedes consultar tu resumen con /resumen."
TOKEN_INVALIDO = "Ese enlace no es válido. Genera uno nuevo desde la app."
TOKEN_VENCIDO = "Ese enlace venció. Genera uno nuevo desde la app."
TOKEN_USADO = "Ese enlace ya se usó. Si no fuiste tú, desvincula Telegram desde la app."
```

**Formato de montos:** separador de miles con punto, decimales con coma, código de moneda al final (`3.105,36 USD`, `1.629.400 ARS`). Los meses en español (`noviembre 2026`).

---

## 8. Servicio en `docker-compose.yml`

```yaml
  bot:
    build: ./bot
    env_file: env/bot.env
    environment:
      - API_URL=http://app:8000/api
    depends_on:
      - app
    restart: unless-stopped
```

---

## 9. Fuera del alcance (no implementar)

- Ejecutar envíos, recargas, pagos o cualquier operación
- Webhooks (se usa long polling)
- Acceso directo a la base de datos
- Guardar historial de conversaciones
- Pagos dentro de Telegram, grupos o canales
- Otros idiomas

---

## 10. Definición de terminado

- [ ] Hitos 1 a 9 completos, con `pytest` en verde
- [ ] Con `USE_MOCK=true`, todo el bot funciona sin backend
- [ ] Con `USE_MOCK=false`, funciona contra el backend real en `docker-compose`
- [ ] Ningún secreto en el repositorio; `infra/env/bot.env.example` completo
- [ ] `bot/README.md` con: cómo crear el bot en BotFather, variables de entorno, cómo correrlo y cómo probar la escena de la demo
- [ ] `bot/PENDIENTES.md` con lo que quedó para producción o requiere coordinación

---

## 11. Escena de la demo (para probar al final)

1. `/start <token>` desde el link de la app → "Listo, Valeria…"
2. `/resumen` → resumen de noviembre con botones
3. "¿Cuánto le mandé a mi mamá este año?" → "2.200,00 USD en 11 envíos a Mamá en 2026…"
4. Reenviar la oferta del falso reclutador → "⚠ Muy probablemente es una estafa (falso reclutador)…"
5. (Desde la app se hace un envío) → llega "Tu envío a Mamá fue entregado…"
