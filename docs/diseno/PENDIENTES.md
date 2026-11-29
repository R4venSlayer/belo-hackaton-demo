# PENDIENTES — frente de UI/UX

> Decisiones que no puedo cerrar solo: necesitan al equipo, al backend o un cambio de contrato.
> Cada una dice qué se hizo mientras tanto para no bloquear el trabajo.
> Regla del repo: cuando la decisión se tome, se anota acá el resultado y se actualiza el documento
> que corresponda (`contratos_api.md`, `DECISIONES.md` o el plan).

---

## Decisiones tomadas (2026-11-28)

| # | Decisión | Quién | Consecuencia |
|---|---|---|---|
| **U1** | **React se queda** para el hackatón; `docs/FASES.md` se corrige (la fase Angular queda para después, no reemplaza esta entrega) | Equipo | El rediseño se ejecuta sobre la PWA actual |
| **U2** | El **fallback local de Radar lo hace el backend**; el frente de UI solo deja la tarjeta y la evidencia | Equipo | MND-001 queda fuera de la cola de UI, esperando al dueño del backend |
| **U3 / U4** | Se **propone el cambio de contrato** (2 campos aditivos) y se pide al backend; la UI espera el campo en vez de sumar o de hacer N+1 | Equipo | `PROPUESTA_CONTRATO.md`; MND-003 y MND-012 bloqueadas por backend |
| **U5** | **Dirección de diseño: evolucionar.** Se conserva el mundo crema/tinta y el arte del globo/ticket; cambia el acento a mandarina, entra Fraunces en cifras héroe, tab bar de 4 y el hilo como motivo | Equipo | `02-SISTEMA-DE-DISENO.md` es la referencia |
| **U10** | El **set de iconos PWA y la tipografía los diseño yo** (normal + maskable, Fraunces self-hosted) | Equipo | Entra en la fase de activos |
| **U13** | **Sin clave de Gemini**: la demo corre con el respaldo local del asistente y de Radar; el dueño del backend agrega la clave después | Equipo | Se valida y documenta solo `fuente: "local"`; MND-001 y MND-032 suben de prioridad |
| **U14** | **El primer ciclo de implementación es solo frontend**: no se tocan `apps/`; MND-001, MND-032 y los 2 campos del contrato quedan para backend | Equipo | Worktree `feat/fase-0-ui`: MND-002, MND-004, MND-018, MND-019 y MND-033 |

### Validación de las vistas nuevas (2026-11-28)

Se reconstruyó el stack sobre `9dbc7a8` y se validó el asistente (§9.4) en 390×844 y por API.
Resultado completo en [`05-VALIDACION-ASISTENTE.md`](05-VALIDACION-ASISTENTE.md). Lo nuevo que necesita
decisión:

| # | Decisión | Opciones | Mientras tanto | Quién |
|---|---|---|---|---|
| **U15** | **§9.4 vs implementación**: la prosa dice que `accion.envio` «lleva `borrador`, `faltan` y `opciones`», pero el endpoint los devuelve en la raíz | (a) Corregir la redacción de §9.4 · (b) Mover los campos dentro de `accion.envio` | El frontend lee la raíz, igual que el ejemplo JSON | Docs + Backend |
| **U16** | **Respaldo local del asistente**: convierte un mensaje sospechoso con cifras en borrador de envío (N1) y descarta el texto pegado al pedir Radar (N2) | (a) Clasificar estafa antes del parser de envíos y pasar el texto · (b) Exigir Gemini en la demo | Documentado como MND-032; el guion no pega mensajes en el chat | Backend |
| **U17** | **Confirmar desde otro dispositivo (MND-004)**: el arreglo «clave nueva» no funciona; la clave de idempotencia vive solo en la operación del backend (N7) | (a) `GET /envios/{id}` devuelve `clave_idempotencia` · (b) `confirmar` acepta una clave nueva si la operación está pendiente | La UI mantiene la confirmación atada al registro local; documentado como bloqueo | Backend |

---

| # | Decisión | Opciones | Mientras tanto | Quién |
|---|---|---|---|---|
| **U1** | **¿React o Angular?** `docs/FASES.md` (fase 4) dice que el frontend será **Angular** y que "reemplaza la PWA en React". La PWA actual es React, funciona y tiene 6 pantallas | (a) React se queda y FASES.md se corrige · (b) Angular llega después del hackatón y esta UI es un prototipo desechable | Se documenta el rediseño sobre React, que es lo que existe | Equipo |
| **U2** | **Radar sin Gemini.** `analizar_estafa()` calcula la regla local y la **descarta** cuando el LLM no responde (`apps/ia/servicio.py:259-263`), devolviendo 503 | (a) Devolver el resultado local con una nota · (b) Dejarlo en 503 y exigir `GEMINI_API_KEY` en la demo | Documentado como P0-3; no toqué backend | Backend |
| **U3** | **Total a pagar.** La UI muestra "USD 291,72 + comisión 0,50" y el total no existe. El contrato prohíbe que el frontend haga aritmética de dinero (§1), así que sumar en React es una violación | (a) Agregar `total_debitado_usd` a `cotizar` y `confirmar` · (b) Permitir la suma en el cliente como excepción documentada | **Resuelto (c0ddf13):** el backend publica `total_debitado_usd` en cotizar, evaluar, confirmar y detalle; la UI muestra "Te descontamos" | Backend + docs |
| **U4** | **N+1 de movimientos.** `/api/me/movimientos` no trae `estado`, `monto_destino`, `moneda_destino` ni `ruta`, y la UI pide `GET /envios/{id}` por cada fila (10-16 llamadas al abrir Inicio o Historial) | (a) Ampliar el serializer de movimientos · (b) Añadir `?expandir=envio` | **Resuelto (c0ddf13):** movimientos trae `estado`, `contraparte_id`, `monto_destino`, `moneda_destino`, `ruta` y `operacion_padre_id`; Inicio y Actividad ya no piden `/envios/{id}` por fila | Backend |
| **U5** | **Confirmar depende del navegador.** El botón de confirmar exige un registro en `localStorage` (`Tracking.tsx:616`): en otro dispositivo la operación queda colgada aunque exista en el backend | ~~(a) Generar clave nueva si no hay registro~~ **descartada** (`_verificar_clave` rechaza cualquier clave distinta, `servicios.py:328-330`) · (b) Devolver la clave en `GET /envios/{id}` o aceptar una nueva al confirmar | **Resuelto (c0ddf13):** el detalle devuelve `clave_idempotencia`; confirmar desde otro dispositivo funciona y la UI usa la clave del backend | Backend |
| **U6** | **Propósito preseleccionado.** El `<select>` arranca en "Apoyo familiar" (`Transfer.tsx:610`); un default que baja el riesgo sin que la persona lo eligiera | (a) Sin selección inicial + validación · (b) "Otro" por defecto | Se dejó como está | Producto |
| **U7** | **Comprobante compartible.** No hay endpoint ni formato. El comprobante muestra el UUID crudo como "Referencia" | (a) Comprobante generado en el cliente (`navigator.share` con texto) · (b) Endpoint `GET /envios/{id}/comprobante` con un id corto | Se propone (a) para la demo | Producto |
| **U8** | **Dispositivo del demo.** `X-Dispositivo` es nuevo en cada navegador, así que **todo envío de la demo muestra "dispositivo que no reconocemos"** y sube el riesgo | (a) Sembrar el hash del dispositivo del demo en `dispositivo` como confiable · (b) Aceptar la señal y usarla en el guion | **Resuelto (c0ddf13):** el build de demo usa un UUID fijo y su hash está sembrado como confiable; R4 ya no suma | Datos + backend |
| **U9** | **"Mi dinero" se parte.** Hoy es una pantalla con 7 secciones (saldo, alertas, resumen, categorías, por destinatario, rendimiento, movimientos) | (a) Resumen en Inicio + `/analisis` con el resto · (b) Dejar una sola pantalla más corta | Se propone (a) en `03-MAPA-DE-PANTALLAS.md` | Producto |
| **U10** | **Activos de marca.** El icono de la PWA sigue siendo el placeholder teal; la app es violeta/indigo. No hay logo en negativo ni versión maskable | (a) Lo diseño yo a partir de la marca actual · (b) Lo hace alguien del equipo | Documentado como P0-10 | Equipo |
| **U11** | **Formato regional.** `money()`/`date()` están fijas a `es-CO`; Valeria es de AR. El contrato dice que la zona horaria la aplica el frontend, pero no expone un locale | (a) Deducir locale y zona del navegador (`navigator.language`, `Intl`) · (b) Agregar `locale` a `/api/me` | Se propone (a) + `pais` de `/api/me` | Producto |
| **U12** | **Modo oscuro.** Los tokens están definidos pero no hay superficie que los use | (a) Hacerlo ahora · (b) Después del pitch | Tokens listos en `02-SISTEMA-DE-DISENO.md` §3.2 | Producto |

---

## Cosas que verifiqué y **no** son problema

Para que nadie las "arregle" sin motivo:

- **Contraste:** los 16 pares del tema actual pasan AA (mínimo 5,77:1). No hay deuda de contraste.
- **JWT:** el interceptor renueva con promesa compartida y reintenta una vez
  (`api.ts:74-109`). Correcto según el contrato §2.2.
- **Idempotencia:** la clave rota cuando cambia monto/ruta/recarga/mensaje y el botón se bloquea
  (`Transfer.tsx:110-115`). Correcto.
- **CSP:** la PWA no pide nada a terceros en runtime. No hay CDN que romper.
- **`X-Dispositivo`:** se genera y se envía en las rutas de envío. Correcto.
- **Build:** 324 KB (≈ 85-90 KB gz). Dentro del presupuesto.
