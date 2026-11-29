# Rediseño implementado — validación final

> Rama `feat/fase-0-ui` · PR [#1](https://github.com/R4venSlayer/belo-hackaton-demo/pull/1)
> Base: `main` `8e2ad19`. Validado el 2026-11-28 en 390×844 y 360×800, claro y oscuro, y desplegado en `mandale.trebollabs.com`.
> Todo lo que sigue se midió en la app corriendo, no leyendo el código.

---

## 1. Alcance

Se ejecutó la evolución definida en `01-CRITICA.md` … `04-PLAN-DE-TRABAJO.md` sin cambiar de
stack (React 19 + Vite) ni tocar el backend:

| Fase | Qué entró |
|---|---|
| Sistema | `tokens.css` (color, tipografía, espacio, radios, movimiento), Fraunces variable self-hosted, iconos SVG inline, shell de 480 px |
| Navegación | Tab bar de 4 (Inicio · Enviar · Actividad · Radar), perfil y asistente en el header, alias de rutas viejas |
| Envío | Destinatarios como paso 1 con historial y búsqueda, segmented **Envía / Recibe**, comparador, saldo disponible |
| Riesgo | `RiskPanel` con nivel y puntos, señales jerarquizadas, decisiones desde `riesgo.opciones`, countdown real y parcial usable |
| Comprobante | Referencia corta copiable, `navigator.share` con fallback, Enviar otro / Volver, cancelada con "Protegiste…" |
| Actividad | Todos los movimientos, agrupados por día, filtros y detalle en `<dialog>` sin N+1 por fila |
| Inicio | Saldo con cuentas y tasa, resumen del mes, destinatarios, rendimiento, alerta de cobro duplicado y últimos envíos |
| Radar | `share_target`, pegar, ejemplos, veredicto estructurado y 503 con verificación manual |
| Estados | Skeletons con la forma final, vacíos compuestos, banner sin conexión y acciones de dinero deshabilitadas |
| PWA | Icono de marca 192/512 + maskable, manifest completo, theme color de papel |
| Tema | Oscuro con tokens, switch Auto/Claro/Oscuro persistido |
| Pruebas | 17 pruebas con el runner nativo de Node: formato y decisiones del envío |

---

## 2. Validación automática

| Qué | Cómo | Resultado |
|---|---|---|
| Tipos | `npm run typecheck` | ✅ |
| Build | `npm run build` | ✅ (≈294 KiB precache) |
| Pruebas | `npm test` | ✅ 17/17 |
| Accesibilidad | axe-core 4.12 con `wcag2a, wcag2aa, wcag21a, wcag21aa` | ✅ **0 violaciones** en 12 pantallas + Inicio oscuro |
| Targets | Altura de todo control interactivo | ✅ **0 elementos <44 px** en las pantallas auditadas (checkbox excluido: su label es el target) |
| Ancho | `scrollWidth` vs `clientWidth` en 360 y 390 | ✅ sin scroll horizontal en Inicio, Actividad, Envío, Radar y Análisis |
| Contraste | Fórmula WCAG 2.1 sobre estilos computados | primario 6,0:1; footer 7,08:1; oscuro: saldo 16,8:1, tarjeta 14,6:1, primario 6,6:1 |

**Pantallas auditadas:** login, Inicio, Actividad, Radar, asistente, Análisis, Perfil, destinatarios,
monto, cotización, riesgo y comprobante; más Inicio en oscuro.

### Pruebas de formato

`frontend/tests/formato.test.ts` cubre montos AR/PE/BO, tasas 2–4 decimales, porcentajes, fechas
relativas, fecha sin hora, mes largo/corto, input de monto y nombre de país. La prueba de
`rate(null)` encontró un guard faltante que ya está corregido.

---

## 3. Pantallas (evidencia)

En `evidencia/rediseno-2026-11-28/`:

| Archivo | Pantalla | Qué se verifica |
|---|---|---|
| `01-inicio.png` | Inicio | saldo en Fraunces, cuentas/tasa, resumen del mes, **ahorro vs banco (41,00 USD)**, destinatarios, alerta y últimos envíos |
| `02-actividad.png` | Actividad | movimientos agrupados por día, filtros y estados por tipo |
| `03-radar.png` | Radar | pegar, ejemplos, privacidad y "cómo funciona" |
| `04-asistente.png` | Asistente | diálogo modal, foco y copy |
| `05-analisis.png` | Análisis | barras por categoría, tasa y movimientos |
| `06-perfil.png` | Perfil | datos, Telegram, tema y preferencias |
| `07-destinatarios.png` | Envío fase 1 | libreta con historial y búsqueda, sin país por defecto |
| `08-monto.png` | Envío fase 2 | segmented Envía/Recibe, saldo y destinatario elegido |
| `09-cotizacion.png` | Envío fase 3 | rutas, comparador bancario y resumen |
| `10-riesgo-alto.png` | Riesgo alto | 85 puntos, 5 señales, esperar/parcial/cancelar y detalles |
| `11-riesgo-pausa.png` | Pausa | countdown del backend y decisiones |
| `12-comprobante.png` | Comprobante | referencia corta, compartir y salidas |
| `13-inicio-oscuro.png` | Inicio oscuro | tokens oscuros y contraste |
| `14-libreta.png` | Destinatarios | búsqueda, historial y alta |
| `15-detalle-destinatario.png` | Detalle | identidad, totales del año y envío |
| `16-radar-local.png` | Radar local | veredicto real sin Gemini y fuente "reglas locales" |
| `17-inicio-sin-conexion.png` | Sin conexión | shell de la PWA + último saldo y ahorro sellados |
| `18-ajustes-aplicacion.png` | Aplicación | instalar PWA y explicar el modo sin conexión |
| `19-dispositivos.png` | Dispositivos | dispositivo actual, confianza y revocación |

El veredicto de Radar ya funciona con la regla local: `POST /api/ia/analizar-estafa` responde
`200` con `fuente: "local"` cuando Gemini no está configurado. La captura `16-radar-local.png`
muestra el veredicto real. El caso con LLM se validó además con una respuesta simulada.

La libreta completa está en `14-libreta.png` y `15-detalle-destinatario.png`.

---

## 4. Qué se corrigió del reporte

- **P0-1 navegación:** 4 tabs, 64 px de target, sin scroll horizontal, perfil en header.
- **P0-2 riesgo:** nivel explícito ("Riesgo alto · 85 puntos"), señales y decisiones ordenadas;
  cancelar deja de ser el último enlace diminuto.
- **P0-4 total:** sigue bloqueado por contrato (MND-003); no se sumó en el cliente.
- **P0-5 formatos:** `formato.ts` con locale de `/api/me`, 2 decimales, 24 h y fechas relativas.
- **P0-6 Envía/Recibe:** segmented siempre visible; 200 USD cotiza 1.371,19 BOB.
- **P0-7 N+1:** eliminado en Actividad; Inicio sigue esperando los campos del contrato.
- **P0-8 libreta:** paso 1 del envío con historial ("Mamá · 13 envíos") y búsqueda.
- **P0-9 comprobante:** referencia corta, compartir, enviar otro, volver; sin UUID crudo.
- **P0-10 marca:** icono nuevo + Fraunces self-hosted; se fue el placeholder teal.
- **P1:** propósito sin default, umbral de recotización, countdown del backend, botones separados,
  skeletons, vacíos, sin conexión, iconos SVG, foco/aria-current, Telegram con polling.
- **P2:** modo oscuro, `share_target`, pruebas de formato.

---

## 5. Backend aplicado (demo desbloqueada)

El mismo ciclo incluyó los cambios de backend que impedían la demo (commit `c0ddf13`):

| Antes | Ahora |
|---|---|
| Radar devolvía 503 sin Gemini | Devuelve la regla local con `fuente: "local"` y señales reales |
| Un mensaje sospechoso pegado se volvía borrador de envío | Se clasifica como estafa y su texto pasa a Radar |
| El total no existía | `total_debitado_usd` en cotizar/evaluar/confirmar/detalle; la UI muestra "Te descontamos" |
| N+1 en Inicio y Actividad | `/me/movimientos` trae `monto_destino`, `moneda_destino`, `ruta`, `contraparte_id`; Inicio ya no pide `/envios/{id}` por fila |
| Confirmar dependía del `localStorage` | `GET /envios/{id}` devuelve `clave_idempotencia`; confirmación cruzada verificada |
| Todo envío marcaba "dispositivo nuevo" | Dispositivo de demo fijo sembrado como confiable (R4 ya no suma) |
| No había forma de ver ni revocar dispositivos | **Centro de dispositivos** en Perfil: actual, confiables, último uso y revocación (R4) |
| El ahorro solo se veía en la cotización | El comprobante muestra **"Ahorraste vs banco"** (20,50 USD en el envío de 200) |

Pruebas: **49 de backend** y **17 de frontend** en verde. El despliegue público es
**https://mandale.trebollabs.com** (túnel de Cloudflare a Caddy en 8095, persistido con
LaunchAgent y contenedor `--restart unless-stopped`). El acceso del jurado muestra la
contraseña en el login porque el build se hizo con `VITE_DEMO_PASSWORD`.

## 6. Demo

El guion completo, con tiempos, fallbacks y las reglas para que el caso de 800 USD llegue a
riesgo alto en vivo, está en [`DEMO-5MIN.md`](../DEMO-5MIN.md). Se ejecutó dos veces seguidas
sobre la URL pública y la semilla limpia: **17,2 s** y **16,9 s** de interacción, sin errores, con
200 USD → bajo (0) → comprobante con ahorro de 20,50 USD; 800 USD a contacto nuevo, cuenta pegada
y 3 cambios de pestaña → **85 puntos**; pausa 14:58 → cancelar → **“Protegiste 800,00 USD”**;
Radar con **veredicto local** y fuente visible. La semilla muestra **41,00 USD** de ahorro del mes
en Inicio antes de empezar.

## 7. Alcance cerrado

Sin tarjetas abiertas. MND-025 (decisiones del envío) y MND-035 (arranque sin conexión con
último estado) quedaron cerradas en este ciclo; el detalle está en §8.

**Nota de integración:** el rediseño y los commits de infraestructura ya están integrados en
`main` (merge `6120462`, publicado). La pista de acceso del jurado y la UI conviven; el despliegue
público sirve `main`.

---

## 8. Presentación

El kit está en [`docs/presentacion/`](../presentacion/): deck de 6 slides en PDF, QR a la URL,
guion con preguntas del jurado y video de respaldo de 38 s (mudo, con subtítulos). El deck se
regenera desde `deck.html`/`render_deck.cjs` y usa las capturas de `docs/diseno/evidencia/`.

## 9. Sin conexión, instalación y operación

- **Arranque sin conexión:** el service worker ya servía el shell; la app ahora detecta
  `navigator.onLine` antes de renovar sesión y muestra `OfflineStart` con el último saldo y
  ahorro guardados (sello de hora). Al volver la red, renueva y entra sola. Validado con
  Playwright en 390 y 360, axe 0 y recuperación automática.
- **Instalación:** panel "Aplicación" en Perfil con `beforeinstallprompt` y fallback para iOS
  ("Añadir a pantalla de inicio").
- **Operación:** `infra/verificar_demo.sh` valida contenedores, API local/pública, manifest,
  `share_target`, `sw.js` sin caché y LaunchAgent del túnel. `db/herramientas/reiniciar_demo.sh`
  restaura `respaldos/semilla.dump` y corre los 6 chequeos del libro mayor; el bot es opcional.
  Runbook completo en [`OPERACION_DEMO.md`](../OPERACION_DEMO.md).

## 10. Cómo reproducir

```bash
cd frontend
npm run typecheck && npm test && npm run build
```

La app se sirvió en `http://localhost:8095` (Caddy de pruebas sobre el `dist` de la rama), con el
stack de `infra/`. El puerto 80 del host estaba ocupado por otro proyecto; por eso se usó 8095 y
`infra/compose.local.yml` (no versionado).

**Credenciales de la demo:** `valeria@demo.mandale.test` + la contraseña de `infra/env/app.env`.
El build del jurado muestra la pista de acceso solo cuando se compila con `infra/desplegar.sh`.
