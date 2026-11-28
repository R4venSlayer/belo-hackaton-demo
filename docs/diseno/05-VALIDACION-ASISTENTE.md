# Validación de las vistas nuevas: el asistente (§9.4)

> Revisión hecha el 2026-11-28 sobre `main` (`9dbc7a8`, «asistente general de la app con contexto de
> la cuenta»), con el stack reconstruido y corriendo: Postgres + Django + Caddy + PWA.
> Todas las capturas y cifras salen de la app en vivo, no de leer el código.

---

## 1. Cómo se validó

| Qué | Cómo |
|---|---|
| Código | `git pull` sobre `3029d5f` → `9dbc7a8`; imágenes `app` y `web` reconstruidas (el contenedor anterior seguía en `3029d5f`: `/api/ia/asistente` daba 404) |
| Viewport | 390×844 (móvil, `hasTouch`), tema y locale del navegador `es-AR` |
| Flujo | Login con la semilla de Valeria → abrir asistente → consulta de saldo → borrador «200 dólares a mamá» → aceptar → formulario precargado |
| Estafa | Chip «¿Es estafa?» + pegar el mensaje del falso reclutador |
| API | 17 llamadas a `POST /api/ia/asistente` con los casos del contrato: consulta, envío, país/moneda, contacto ambiguo, cuenta inventada, mensaje mal formado, rol final incorrecto |
| Pruebas | `manage.py test apps.ia` → 6 pruebas OK; `npm run typecheck` → OK |
| Red | 27 peticiones `/api/*` en la sesión completa; la petición de estafa sigue devolviendo **503** |

**Condición conocida:** `GEMINI_API_KEY` está vacía. Todo el asistente respondió con `fuente: "local"`;
el camino con Gemini no se pudo validar (queda para el dueño del backend).

---

## 2. Lo que funciona (y no hay que tocar)

| # | Hecho | Evidencia |
|---|---|---|
| 1 | El endpoint existe, autentica y autoriza | 401 sin token, 403 con `X-Service-Key` del bot, 400 con el último mensaje del asistente |
| 2 | El respaldo local contesta sin Gemini | Saldo, resumen del mes, movimientos, rendimiento, por destinatario y cambio de pantalla |
| 3 | El borrador se valida en el backend, no en la IA | Una cuenta inventada en el `borrador` del cliente se descarta; una moneda no nombrada se pone en `null` |
| 4 | La moneda nombrada manda | «son 300 soles para Carlos» → `PEN`, `PE`, contacto Carlos, `faltan: []` |
| 5 | El envío no se ejecuta desde el chat | «200 dólares a mamá» → resumen con 3 acciones; «Sí, preparar el envío» abre `/enviar/mensaje` con monto 200 USD, país Bolivia y Mamá |
| 6 | La respuesta no inventa cifras de la cuenta | El backend descarta números que no salgan de la persona o de los datos del producto |
| 7 | Cifras de consulta desde la API real | «Mi saldo» → `2.813,14 USD` (1.649,28 USD + 1.629.400 ARS ≈ 1.163,86 USD) |
| 8 | Accesibilidad básica del chat | `aria-live="polite"` en el log, `role="dialog"`, foco al campo al abrir, `Esc` cierra |

---

## 3. Hallazgos nuevos

| # | Sev. | Área | Hallazgo | Evidencia | Tarjeta |
|---|---|---|---|---|---|
| **N1** | **P0** | backend · apps/ia | **Un mensaje sospechoso con cifras se convierte en borrador de envío.** El respaldo local solo detecta estafa si el texto dice «estafa» o «sospechos»; si no, cualquier texto con dígitos cae en el parser de envíos (`asistente.py:301` y `:315-328`) | «Me llegó este mensaje: *…depositar 20 dólares… ganarás 500 al día…*» → `accion: envio`, `monto: 20 USD`, respuesta «¿A quién se lo envías?» | MND-032 |
| **N2** | P1 | backend · apps/ia | **El respaldo local descarta el mensaje pegado al pedir Radar** (`texto_estafa: None`), así que la persona tiene que pegarlo dos veces; con Gemini el modelo sí lo extrae | «¿esto es estafa? me escribió un reclutador: …» → `accion: estafa`, `texto: null` | MND-032 |
| **N3** | P1 | frontend · Chat | **El chip y las acciones del chat miden 30 px de alto** (el sistema pide ≥44). El FAB de 58 px tapa el selector «Destinatario» en `/enviar` | Medición DOM: chips 30 px; captura `05-borrador-en-formulario.png` | MND-033 |
| **N4** | P2 | frontend · Chat | **El borrador del asistente reutiliza los copys del agente de portapapeles**: «El agente preparó este borrador» / «Revisa los datos del mensaje», y la pestaña activa desaparece en subrutas | Captura `05-borrador-en-formulario.png`; nav sin `aria-current` | MND-033 |
| **N5** | P2 | frontend · Chat | **El diálogo no atrapa el foco** (`role="dialog"` sin `aria-modal` ni ciclo de Tab); el foco se va al contenido de atrás | Inspección de atributos + Tab | MND-034 |
| **N6** | P2 | backend · docs | **§9.4 dice que `accion.envio` «lleva `borrador`, `faltan` y `opciones`»**, pero la implementación los devuelve en la raíz (igual que el ejemplo JSON). Además `borrador` vuelve `{}` y no `null` fuera de un envío | Respuestas reales del endpoint | PENDIENTES |
| **N7** | **P0** | backend · apps/envios | **La clave de idempotencia no se puede regenerar en el cliente.** El arreglo propuesto para MND-004 («si no hay registro, generar una clave nueva») no puede funcionar: `_verificar_clave` rechaza cualquier clave distinta de la de la operación (`servicios.py:328-330`) y `GET /envios/{id}` no la devuelve. Confirmar desde otro dispositivo sigue siendo imposible sin backend | Con la operación creada por API y sin registro local, la UI mostró el botón pero el `POST /confirmar` devolvió 400 «No corresponde a este envío»; la operación siguió `pendiente` | MND-004 |


### Lo que no es un problema

- **No hay regresión de contrato en lo validado.** Los campos de §9.4 llegan y el frontend los consume;
  el desacuerdo de N6 es de redacción, no de forma.
- **El 503 de Radar no es del asistente.** El chat muestra el mensaje de respaldo correcto; el que falla
  es `POST /api/ia/analizar-estafa`, que sigue lanzando `ServicioNoDisponible` con la regla local ya
  calculada (`apps/ia/servicio.py:262-263`, MND-001). Ahora el chat también depende de ese arreglo.
- **El borrador no mueve dinero.** No llama a cotizar, evaluar ni confirmar; la persona siempre pasa
  por el formulario.

---

## 4. Impacto en el guion de la demo

| Paso | Estado con `9dbc7a8` y sin Gemini |
|---|---|
| 2-5 · Enviar 200 USD a Mamá | ✅ Funciona; el chat además prepara el borrador |
| 6-7 · Riesgo alto | ✅ Sin cambios (MND-008 sigue pendiente: la pantalla no dice «riesgo alto» con jerarquía) |
| 8 · Radar con el mensaje del falso reclutador | ❌ 503 (MND-001). El chat tampoco lo rescata: el respaldo local no extrae el texto (N2) |
| — · Pegar un mensaje sospechoso en el chat | ❌ Se interpreta como envío de 20 USD (N1) |

**Consecuencia:** mientras no haya clave de Gemini, el paso que gana la demo (Radar) sigue roto en las
dos puertas de entrada. MND-001 y MND-032 son el mismo incendio visto desde dos lados.

**MND-004 no es un bug de frontend.** Se probó el arreglo propuesto y el backend lo rechaza (N7). Para
cerrarla hace falta que `GET /envios/{id}` devuelva `clave_idempotencia` o que `confirmar` acepte una
clave nueva cuando la operación está pendiente.

---

## 5. Evidencia

En `evidencia/validacion-2026-11-28/`:

| Archivo | Qué muestra |
|---|---|
| `01-inicio.png` | Inicio con el asistente cerrado y la nav de 6 enlaces desbordada |
| `02-chat-vacio.png` | Asistente abierto; chips de 30 px y FAB de 58 px |
| `03-chat-saldo.png` | Consulta de saldo con cifras de `/api/me/saldo` |
| `04-chat-borrador.png` | «200 dólares a mamá» → resumen con las 3 acciones |
| `05-borrador-en-formulario.png` | Formulario precargado; el FAB tapa el selector de destinatario |
| `06-chat-estafa-503.png` | El mensaje del falso reclutador y el aviso de servicio no disponible |
| `07-chat-sin-conexion.png` | Sin red: el chat no miente, avisa que no pudo conectar |

---

## 6. Recomendación

1. **Backend (P0):** MND-001 y MND-032 juntos, como un solo cambio del respaldo local: si no hay LLM,
   clasificar el mensaje pegado como estafa antes de intentar un envío y devolver su texto a Radar.
2. **Frontend (este ciclo):** MND-002 (formatos), MND-016 (foco y `aria-current`), MND-018
   (umbral de recotización), MND-019 (propósito sin default) y MND-033 (targets y FAB del chat).
   **MND-004 queda bloqueada por backend (N7)**: no se puede confirmar desde otro dispositivo
   generando una clave nueva.
3. **Después:** MND-007 (tab bar) y MND-008 (`RiskPanel`) son el siguiente salto visible; no bloquean
   la validación de hoy.
