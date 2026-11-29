# Mapa de pantallas, flujos y estados — Mándale

> Arquitectura de información y comportamiento de cada pantalla. Todo lo que aparece acá está
> sostenido por `docs/contratos_api.md`; cuando algo no tiene endpoint, se dice explícitamente y
> **no se dibuja** (ver `PENDIENTES.md`).

---

## 1. Navegación

### 1.1 Lo que hay hoy

Seis enlaces en una fila (`App.tsx:419-441`): Inicio · Enviar · Historial · Mi dinero · ¿Es estafa?
· Ajustes, más "Demo/Salir" a la derecha. A 390 px, la nav mide 400 px de contenido dentro de 358
px: **se desliza horizontalmente**. No hay tab bar, no hay área de pulgar, y "Ajustes" pesa lo
mismo que "Enviar".

### 1.2 Destino

**4 tabs, siempre visibles, cada una con su propia pila:**

```
┌─────────────┬─────────────┬─────────────┬─────────────┐
│   Inicio    │   Enviar    │  Actividad  │    Radar    │
└─────────────┴─────────────┴─────────────┴─────────────┘
```

| Tab | Qué promete | Absorbe hoy |
|---|---|---|
| **Inicio** | "cómo estoy y qué hice este mes" | Inicio + las secciones de resumen de "Mi dinero" |
| **Enviar** | "mandar plata ahora" | Enviar + seguimiento + comprobante |
| **Actividad** | "todo lo que se movió" | Historial + movimientos de "Mi dinero" + análisis |
| **Radar** | "¿esto es estafa?" | ¿Es estafa? + el asistente como acción secundaria |
| Perfil | cuenta, Telegram, preferencias | Ajustes + "Salir" |

- Re-tocar la tab activa vuelve a su raíz (patrón nativo).
- El flujo de envío es una **pantalla de pila sobre las tabs**: es un momento de atención completa,
  como un checkout.
- Perfil entra desde el avatar del header de Inicio (push), no es una quinta tab.
- **Toda acción que mueve plata termina en `replace`**, nunca en `push`: después de confirmar, el
  botón "atrás" no puede volver al formulario con los datos cargados.
- Inicio → Enviar con un destinatario preseleccionado: `push('/enviar?destinatario=<id>')`.

### 1.3 Migración de rutas (sin romper enlaces)

| Hoy | Destino | Nota |
|---|---|---|
| `/` | `/` | Igual |
| `/enviar` | `/enviar` | Igual; gana la fase de destinatarios |
| `/historial` | `/actividad` | `redirect` en el router propio |
| `/dinero` | `/` (resumen) + `/analisis` | Partir el muro de 7 secciones |
| `/seguridad` | `/radar` | `redirect` |
| `/ajustes` | `/perfil` | `redirect` |
| `/envios/:id` | `/envio/:id` | Mantener ambas mientras dure la demo |

El router actual es propio (`pushState` + evento `popstate`, `api.ts:227-231`). Con 6 rutas alcanza:
agregar una tabla de alias y `replaceState` para los redirects, sin meter una dependencia.

---

### 1.4 Rutas objetivo

| Ruta | Pantalla | Presentación |
|---|---|---|
| `/entrar` | Login | Pantalla completa, sin tabs |
| `/` | Inicio | Tab |
| `/enviar` | Envío (flujo transformable) | Pila sobre tabs |
| `/envio/:id` | Estado del envío (pausa, en curso, resultado) | Pila sobre tabs |
| `/actividad` | Movimientos | Tab |
| `/analisis` | Gasto por categoría, rendimiento, por destinatario | Push desde Inicio/Actividad |
| `/radar` | Radar (analizar mensaje) | Tab |
| `/destinatarios` | Libreta | Push desde Inicio/Enviar |
| `/destinatarios/nuevo` | Alta de destinatario | Sheet a pantalla completa |
| `/destinatarios/:id` | Detalle + historial | Push |
| `/perfil` | Perfil | Push |
| `/perfil/telegram` | Vincular Telegram | Push |
| `/perfil/preferencias` | Preferencias | Push |
| `/offline.html` | Sin conexión | Estática, fuera del router |

---

## 2. Arranque en frío (el momento más delicado)

```
                  ┌──────────────────────────┐
   abre la app →  │ Splash con la marca      │  (nunca un spinner solo)
                  └────────────┬─────────────┘
                               │ en paralelo:
                               │ POST /api/auth/token/renovar
                 ┌─────────────┴─────────────┐
         200 (hay sesión)              401 (no hay)
                 │                            │
        ┌────────▼────────┐         ┌─────────▼─────────┐
        │ render Inicio   │         │ render /entrar    │
        │ (replace)       │         │ (replace)         │
        └─────────────────┘         └───────────────────┘
```

Reglas:

- **El splash no es un logo girando**: es el hilo dibujándose. Tiempo mínimo visible 300 ms para
  que no parpadee.
- Nunca se pinta el home vacío antes de tener usuario: se pinta el **esqueleto del home** con la
  forma final (que no se mueva nada al llegar los datos).
- Si `renovar` falla por red (no por 401), se entra en **modo "sin conexión"**: shell + último
  estado conocido marcado con hora, y se reintenta al volver la red.
- El `X-Dispositivo` se genera en el primer arranque: `crypto.randomUUID()` guardado en
  `localStorage` con la clave `mandale-dispositivo`. Es el único dato que vive en localStorage
  (el token, jamás).

---

## 3. Login — `/entrar`

| | |
|---|---|
| **Objetivo** | Entrar con email y contraseña, sin fricción y sin filtrar información |
| **Datos** | `POST /api/auth/token` (con `X-Requested-With: mandale-pwa`) |
| **Estados** | inicial · enviando (botón con hilo) · error credenciales · error origen · 429 (bloqueo 1 min con cuenta atrás) · sin conexión |
| **Notas** | Un solo mensaje para email inexistente y contraseña incorrecta (el contrato lo exige). El campo de contraseña tiene "mostrar". Autofocus en email. `autocomplete="email"` / `current-password`. |

**Copy:** título "Entra a Mándale"; subtítulo "Tu plata entre países, en un solo lugar".
Error: "El correo o la contraseña no coinciden." + "Volver a intentar". 429: "Demasiados intentos.
Espera un minuto."

**Demo:** el equipo usa `valeria@demo.mandale.test` + `DEMO_PASSWORD`. La pantalla de login **no se
muestra en el pitch**: se entra antes de empezar.

---

## 4. Inicio — `/`

| | |
|---|---|
| **Objetivo** | Responder en 3 segundos: cuánto tengo, qué moví este mes, quién recibió, qué me protege |
| **Datos** | `/api/me` · `/api/me/saldo` · `/api/me/resumen` · `/api/me/por-destinatario` · `/api/me/rendimiento` · `/api/me/alertas` · `/api/me/movimientos?limite=3` · `/api/envios/{id}` si hay pausa |
| **Estados** | cargando (esqueleto con la forma exacta) · con datos · primer uso (sin movimientos) · error parcial (una sección falla, las demás viven) · sin conexión (último estado + sello de hora) |
| **Notas** | **Cada sección carga de forma independiente**: si falla `rendimiento`, no se cae el saldo. Es la diferencia entre una pantalla rota y una sección ausente. |

Secciones en orden (detalle en `02-SISTEMA-DE-DISENO.md` §13). La tarjeta de **envío en pausa** va
tercera, arriba de las acciones: es lo único que el usuario tiene pendiente y lo que la app le debe
recordar.

---

## 5. Enviar — `/enviar` (el flujo que gana el hackatón)

Una sola pantalla que se transforma en 4 fases. No es un wizard de páginas: es una **máquina de
estados** con una barra de hilo arriba que avanza.

```
FASE 1            FASE 2              FASE 3                 FASE 4
¿A quién?    →    ¿Cuánto?      →     Cómo llega        →    Decisión
destinatario      monto + modo        rutas + costo           riesgo + CTA
                  + saldo             + recarga               (según nivel)
```

### Fase 1 — ¿A quién?

- Lista de destinatarios con `conocido` visible: "Mamá · Bolivia · 11 envíos" vs "Juan P. · Perú ·
  **primera vez**".
- Buscar por nombre (filtro local, sin endpoint).
- "Nuevo destinatario" abre `/destinatarios/nuevo` como sheet.
- Si viene `?destinatario=<id>`, salta a la fase 2.

### Fase 2 — ¿Cuánto?

- Monto grande editable, segmented **Envía / Recibe** (`modo`: `envia` = USD que sale, `recibe` =
  moneda del destinatario).
- Debajo: "Sale de tu saldo en USD · te quedan USD 120,40" (si el saldo es insuficiente, no se
  bloquea el paso: la fase 3 ofrece la recarga).
- `POST /api/envios/cotizar` se llama con debounce de 400 ms y **cancela la petición anterior**
  (`AbortController`). Nunca se muestra una cotización vieja como si fuera nueva.

### Fase 3 — Cómo llega (la pantalla que gana el pitch)

- Tarjetas de ruta con `comision_usd`, `monto_destino`, `llega_en` y la marca `recomendada`.
- **Comparador honesto** con `referencia_banco_tradicional`: "Por banco: USD 21 y 2-3 días" al lado
  de la ruta elegida. Es el argumento de impacto del reto, dentro del producto.
- Si `recarga.necesaria`: bloque "Te faltan USD 80,10. Los cambiamos desde tus pesos (ARS 112.140)"
  con un switch para incluir la recarga en el envío (`recargar: true`).
- CTA: "Continuar" → `POST /api/envios/evaluar` con `clave_idempotencia` generada **una vez por
  intento** y `senales` (`pego_cuenta` desde el evento `paste` del campo identificador,
  `cambios_pestana` desde `visibilitychange` mientras el flujo está abierto).

### Fase 4 — Decisión (renderiza lo que manda el backend)

| `riesgo.nivel` | Se ve | CTA primario |
|---|---|---|
| `bajo` | "Todo en orden" + señales (si hay) | **Confirmar envío** |
| `medio` | "Una pregunta antes: ¿para qué es?" + chips de `catalogo.propositos` | **Responder** → `POST /proposito` → se recalcula y se re-renderiza |
| `alto` | Señales + "Podés esperar 15 minutos, enviar una parte o cancelar" | **Esperar 15 minutos** (primaria) · "Enviar solo USD 100" · "Cancelar" |

Reglas de la fase 4:

- Las opciones se pintan **desde `riesgo.opciones`**, no hardcodeadas.
- `monto_parcial_max_usd` se muestra en el botón ("Enviar solo USD 100").
- La clave de idempotencia del `confirmar` es **la misma** si el usuario toca dos veces; el botón
  se deshabilita al primer toque (doble toque = un envío).
- Un `pendiente` vence a los 30 minutos: si el usuario vuelve, se muestra "Esta cotización venció.
  Actualizamos el monto" y se vuelve a evaluar en vez de fallar con 409.

### Fase 5 — Resultado (`/envio/:id`)

Tres finales, cada uno con su pantalla:

| Final | Qué se ve | Acciones |
|---|---|---|
| **Completada** | Monto destino, "Mamá recibe Bs 1.392 en minutos", comisión y tasa, sello de hora | Compartir comprobante · Enviar otro · Volver al inicio |
| **Pausada** | Countdown a `disponible_desde`, "No se movió nada todavía" | Retomar (cuando llega la hora) · Cancelar |
| **Cancelada** | "Protegiste USD 800" si `estafa_evitada` | Analizar el mensaje en Radar · Volver |

Compartir comprobante: `navigator.share` con texto; si no está disponible, `clipboard.writeText`.
(El comprobante visual como imagen es P2: requiere generarlo en canvas.)

---

## 6. Actividad — `/actividad`

| | |
|---|---|
| **Objetivo** | Encontrar un movimiento y entenderlo sin leer un JSON |
| **Datos** | `/api/me/movimientos?desde&hasta&tipo&categoria&limite&cursor` |
| **Estados** | cargando · con datos · vacío (sin movimientos en el filtro) · fin de lista · error · sin conexión |
| **Notas** | Agrupación por día con encabezado ("Hoy", "Ayer", "12 nov") usando la zona del dispositivo. Scroll infinito por `cursor` (20 por página). Filtros por chips: Todos · Envíos · Gastos · Ingresos · Conversiones. |

- Cada fila: icono por tipo, descripción (`descripcion`), contraparte, monto con signo, badge
  `cobro_duplicado` cuando `alerta` viene.
- El signo y el monto son **los del backend** (`monto_usd` con signo, y en envíos ya incluye la
  comisión). La UI no recalcula.
- Tocar una fila abre el detalle como sheet (50%): fecha completa, estado, moneda original, tasa,
  comisión, contraparte, mensaje, alerta. Si es un envío, link a `/envio/:id`.
- Empty: "Todavía no hay movimientos en este período." + acción "Ver todo el año".
- `/analisis` (push): gasto por categoría (barras horizontales), rendimiento (línea de tasa +
  "+21,95%"), por destinatario (ranking). **Sin librería de gráficos.**

---

## 7. Radar — `/radar`

| | |
|---|---|
| **Objetivo** | Convertir "¿esto es estafa?" en una respuesta en 5 segundos, desde el lugar donde llega el mensaje |
| **Datos** | `POST /api/ia/analizar-estafa` (`{texto}`) |
| **Estados** | inicial (vacío con ejemplos) · texto cargado · analizando (hilo) · veredicto · 503 servicio_no_disponible (mensaje de respaldo) · sin conexión |
| **Prioridad** | **P0** — es la función que gana el 20% de innovación |

**Tres puertas de entrada, en este orden de importancia:**

1. **Compartir desde WhatsApp** (`share_target`): el mensaje llega por query (`?texto=`) y se
   analiza solo. Es el momento de demo.
2. **Pegar**: botón "Pegar mensaje" con `navigator.clipboard.readText()` (con permiso y fallback a
   `paste` del textarea).
3. **Escribir/pegar a mano**: textarea de 5 líneas + "Analizar".

Resultado (lo que devuelve el contrato, sin inventar):

```
┌────────────────────────────────────────┐
│  PROBABLE ESTAFA · falso reclutador    │   ← veredicto + tipo
│                                        │
│  ● Piden un pago para seguir           │   ← señales (lista)
│  ● Presión: "hoy" y "más candidatos"   │
│  ● Te seleccionan sin entrevista       │
│                                        │
│  Qué hacer                             │
│  Busca la empresa en su web oficial…   │   ← que_hacer, en bloque propio
│                                        │
│  [ Analizar otro mensaje ]             │
└────────────────────────────────────────┘
```

- El texto analizado no se guarda (contrato): decirlo en una línea al pie, es un argumento de
  confianza.
- `sin_senales` no es "es seguro": es "no encontramos señales de estafa, igual verificá por otro
  canal". El copy cambia el veredicto sin prometer nada.
- "Ejemplos" de un toque (falso reclutador / familiar / soporte) para demo sin pegar nada.

---

## 8. Destinatarios — `/destinatarios`

| | |
|---|---|
| **Objetivo** | Tener la libreta clara y agregar a alguien sin miedo |
| **Datos** | `GET/POST /api/destinatarios` |
| **Estados** | cargando · con datos · vacío ("Agrega a la primera persona a la que le mandás plata") · error · sin conexión |
| **Notas** | Fila: nombre, país (bandera + nombre), relación, método, identificador enmascarado, badge "primera vez" si `conocido: false`. |

**Alta (`/destinatarios/nuevo`, sheet a pantalla completa):**

- Campos: nombre, país (`catalogos.paises`), relación, método (`billetera | cuenta_bancaria | qr`),
  identificador.
- El campo identificador escucha `paste` y manda `pego_identificador: true` (es la señal R9).
- Validación en cliente **solo de forma** (largo mínimo, no vacío); la validez real la decide el
  backend. Errores inline, nunca un toast genérico.
- Al crear, se vuelve al envío con el nuevo destinatario seleccionado (no a la lista): el usuario
  venía a mandar plata.

**Detalle (`/destinatarios/:id`):** datos + historial del año (`/api/me/por-destinatario?destinatario=`),
total, comisiones, último envío. Acción "Enviar dinero" (push a `/enviar?destinatario=`).

---

## 9. Perfil — `/perfil`

| | |
|---|---|
| **Objetivo** | Ver quién soy, cómo me avisan y cómo me protejo |
| **Datos** | `/api/me` · `/api/me/preferencias` · `/api/telegram/estado` |
| **Estados** | cargando · con datos · error · sin conexión |

- Cabecera: nombre, email, país, segmento (`freelancer`), desde cuándo.
- **Telegram** (`/perfil/telegram`): estado, vincular, desvincular.
- **Preferencias** (`/perfil/preferencias`): ocultar montos en Telegram (existe), umbral de alerta
  (existe), idioma (solo `es`). El "modo discreto" local es PENDIENTE 5.
- **Sesión**: "Cerrar sesión" (destructivo, texto rojo, confirmación inline, no modal).
- Dispositivos y sesiones activas: P2 (no hay endpoint; la tabla `dispositivo` existe).

---

## 10. Vincular Telegram — `/perfil/telegram`

```
[ Vincular ] → POST /api/telegram/vincular
             → { enlace, expira_en }
             → mostrar QR + botón "Abrir Telegram"
             → polling GET /api/telegram/estado cada 3 s (máx. 30 intentos)
             → vinculado: "Listo, Valeria. Te avisamos por acá." 
             → expirado (10 min): "El enlace venció" + "Generar otro"
```

- El QR se genera con una librería mínima (`qrcode` ~6 KB) o un SVG propio.
- El botón "Abrir Telegram" usa `tg://` en móvil y `https://t.me/...` como fallback.
- Nunca se muestra el token en pantalla (solo dentro del link).

---

## 11. Estados globales (transversales)

| Situación | Comportamiento |
|---|---|
| **401 `token_expirado`** | Interceptor: una sola promesa de renovación compartida, reintentar **una** vez la llamada original. Si falla: sheet "Tu sesión venció" → `/entrar` con `replace`. |
| **403 `origen_no_permitido`** | Error de configuración, no del usuario: mensaje neutro + reintentar. |
| **429** | Login: cuenta atrás de 60 s en el botón. Analizar estafa: usar mientras el LLM se recupera. |
| **409 `saldo_insuficiente`** | En el flujo: abre el bloque de recarga con el monto exacto faltante (`detalles.faltan_usd`). |
| **409 `falta_proposito`** | Vuelve a la fase de propósito con foco en los chips. |
| **409 `en_pausa`** | Va a `/envio/:id` con el countdown de `detalles.disponible_desde`. |
| **409 `estado_invalido`** | "Este envío ya no está disponible" + volver a cotizar. |
| **409 `clave_repetida_otros_datos`** | No debería pasar (bug del cliente): se genera clave nueva y se avisa en consola, nunca al usuario. |
| **503 `servicio_no_disponible`** | Radar: mensaje de respaldo + qué hacer manualmente. Envío: seguir con reglas locales (el backend ya lo hace). |
| **Sin conexión** | Banner persistente con hora de los últimos datos; acciones que mueven plata deshabilitadas con explicación ("Necesitás conexión para enviar"). |
| **PWA instalada / offline total** | `/offline.html` con la marca y "Volver a intentar". |

---

## 12. Estados vacíos (copy exacto)

| Pantalla | Título | Cuerpo | Acción |
|---|---|---|---|
| Actividad | "Todavía no hay movimientos" | "Cuando mandes o recibas dinero, lo ves acá." | "Enviar dinero" |
| Actividad (filtro) | "Nada en este filtro" | "Probá con otro tipo o con todo el año." | "Ver todo" |
| Destinatarios | "Tu gente, en un solo lugar" | "Agregá a la primera persona a la que le mandás plata." | "Agregar destinatario" |
| Radar | "¿Te llegó algo raro?" | "Pegá el mensaje y te decimos si tiene señales de estafa." | "Pegar mensaje" |
| Alertas | (no aplica) | sin alertas no se muestra la sección | — |
| Análisis | "Todavía no hay datos" | "Necesitás al menos un envío o un gasto este mes." | "Ver movimientos" |

---

## 13. Matriz contrato → pantalla

Todo endpoint del contrato, con la pantalla que lo consume. Lo que no tiene pantalla es deuda
visible.

| Endpoint | Pantalla | Prioridad |
|---|---|---|
| `POST /api/auth/token` | Login | P0 |
| `POST /api/auth/token/renovar` | Arranque (interceptor) | P0 |
| `POST /api/auth/salir` | Perfil | P1 |
| `GET /api/me` | Inicio (saludo), Perfil | P0 |
| `GET /api/catalogos` | Alta de destinatario, propósito | P0 |
| `GET /api/me/saldo` | Inicio | P0 |
| `GET /api/me/resumen` | Inicio | P0 |
| `GET /api/me/movimientos` | Actividad, Inicio (3) | P0 |
| `GET /api/me/gasto-por-categoria` | Análisis | P1 |
| `GET /api/me/por-destinatario` | Inicio, Análisis, Detalle de destinatario | P1 |
| `GET /api/me/rendimiento` | Inicio, Análisis | P1 |
| `GET /api/me/alertas` | Inicio (banner) | P1 |
| `GET/PATCH /api/me/preferencias` | Preferencias | P2 |
| `GET /api/destinatarios` | Envío (fase 1), Libreta | P0 |
| `POST /api/destinatarios` | Alta de destinatario | P0 |
| `POST /api/envios/cotizar` | Envío (fase 3) | P0 |
| `POST /api/envios/evaluar` | Envío (fase 4) | P0 |
| `POST /api/envios/{id}/proposito` | Envío (fase 4, nivel medio) | P0 |
| `POST /api/envios/{id}/confirmar` | Envío (fase 4 → resultado) | P0 |
| `POST /api/envios/{id}/esperar` | Envío (nivel alto) | P1 |
| `POST /api/envios/{id}/parcial` | Envío (nivel alto) | P1 |
| `POST /api/envios/{id}/cancelar` | Envío (nivel alto) | P0 |
| `GET /api/envios/{id}` | `/envio/:id` (retomar pausa) | P1 |
| `POST /api/telegram/vincular` | Vincular Telegram | P1 |
| `GET /api/telegram/estado` | Vincular Telegram | P1 |
| `POST /api/telegram/desvincular` | Perfil | P2 |
| `POST /api/ia/analizar-estafa` | Radar | **P0** |
| `POST /api/demo/reiniciar` | **Ninguna** (solo equipo, con `X-Service-Key`) | — |
| `POST /api/ia/interpretar` | **Ninguna** (es del bot) | — |
| `POST /api/telegram/confirmar` | **Ninguna** (es del bot) | — |

Cobertura: 25 de 29 endpoints tienen pantalla. Los 4 sin pantalla son correctos por diseño
(bot/servicio).

---

## 14. Flujo de demo (la secuencia que se toca en el pitch)

Ver `04-PLAN-DE-TRABAJO.md` §5. La regla de oro del mapa: **cada pantalla de la demo tiene que
tener un "atrás" que no rompa la historia y un estado de error que se pueda mostrar si algo falla.**
En una demo en vivo, el estado de error *es* parte de la demo.
