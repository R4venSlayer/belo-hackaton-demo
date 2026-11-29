# Diseño — Mándale

Revisión de producto, UI y UX hecha sobre la PWA en `main` (`3029d5f`), con el stack corriendo y
las pantallas capturadas.

| Documento | Qué contiene | Cuándo leerlo |
|---|---|---|
| [`01-CRITICA.md`](01-CRITICA.md) | Evidencia del estado actual, 10 hallazgos P0, 14 P1, heurísticas, accesibilidad, performance, técnico, riesgos de demo | Antes de tocar código |
| [`02-SISTEMA-DE-DISENO.md`](02-SISTEMA-DE-DISENO.md) | Concepto (**el hilo**), paleta medida, tipografía, componentes, motion, copy, tokens, manifest, migración desde el sistema actual | Al construir cualquier pantalla |
| [`03-MAPA-DE-PANTALLAS.md`](03-MAPA-DE-PANTALLAS.md) | Navegación (tab bar), rutas, 18 pantallas con estados, flujos, matriz contrato → pantalla | Al planear una pantalla |
| [`04-PLAN-DE-TRABAJO.md`](04-PLAN-DE-TRABAJO.md) | Fases con criterios verificables, guion de demo (5 min), pitch (5 slides), DoD y presupuesto | Al ejecutar |
| [`PENDIENTES.md`](PENDIENTES.md) | 12 decisiones que necesitan al equipo/backend/contrato, y lo que **no** hay que "arreglar" | Al empezar cada día |
| [`PROPUESTA_CONTRATO.md`](PROPUESTA_CONTRATO.md) | Los 2 campos aditivos que faltan (total a pagar y datos del movimiento) con JSON exacto y casos de verificación | Para hablar con backend |
| [`05-VALIDACION-ASISTENTE.md`](05-VALIDACION-ASISTENTE.md) | Validación en vivo de las vistas nuevas del asistente (§9.4, `9dbc7a8`): lo que funciona, 6 hallazgos nuevos y su impacto en la demo | Antes de tocar el chat o Radar |
| [`06-VALIDACION-REDISENO.md`](06-VALIDACION-REDISENO.md) | Rediseño implementado en `feat/fase-0-ui`: pantallas, 0 violaciones de axe, targets y contraste medidos, pendientes de backend | Para revisar el PR #1 |

## Evidencia

Capturas reales de la app corriendo (390×844 salvo las de escritorio), en `evidencia/`:

| Archivo | Pantalla |
|---|---|
| `01-login.png` | Login (hero con globo, avión y ticket) |
| `02-home.png` | Inicio con saldo y últimos envíos |
| `03-enviar.png` | Formulario de envío |
| `04-cotizacion.png` | Cotización con rutas y comparador |
| `05-tracking.png` | Seguimiento con propósito (riesgo medio) |
| `06-comprobante.png` | Comprobante de envío completado |
| `07-historial.png` | Historial |
| `08-dinero.png` | "Mi dinero" (7 secciones) |
| `09-estafa-inicial.png` | Radar vacío |
| `10-estafa-resultado.png` | Radar con el servicio caído (503) |
| `11-ajustes.png` | Ajustes (Telegram + preferencias) |
| `12-chat.png` | Asistente flotante |
| `13-riesgo-alto.png` | **Envío de riesgo alto (95 puntos) — la pantalla clave** |
| `14-home-escritorio.png` | Inicio a 1440×900 (el diseño original) |
| `15-dinero-escritorio.png` | "Mi dinero" a 1440×900 |
| `ui-actual-390.png` | La PWA de 26 líneas, antes del merge (histórico) |

Las vistas nuevas del asistente (`9dbc7a8`) tienen su propia evidencia en
`evidencia/validacion-2026-11-28/`, con el detalle en [`05-VALIDACION-ASISTENTE.md`](05-VALIDACION-ASISTENTE.md).

El rediseño de `feat/fase-0-ui` tiene 19 capturas finales en
`evidencia/rediseno-2026-11-28/`, con el detalle en [`06-VALIDACION-REDISENO.md`](06-VALIDACION-REDISENO.md).

Las capturas se regeneran abriendo `http://localhost:8090` con el stack de `infra/` y la semilla de
Valeria (`valeria@demo.mandale.test` / `DEMO_PASSWORD`).

## Tablero

Los 30 hallazgos están como tarjetas en el tablero local `mandale` (fuera del repo, como el resto de
tableros del perfil):

```
~/.hermes/profiles/hst/backlog/mandale/
├── backlog.yaml      # fuente única (MND-001 … MND-030)
├── KANBAN.md         # vista generada
└── dashboard.html    # vista con filtros
```

Regenerar: `python3 ~/.hermes/profiles/hst/backlog/board/build.py --board mandale`.
Editar tarjetas: `board/edit.py mandale MND-007 state=in_progress`.

## Cómo se validó

- Stack completo: `docker compose up db app web` (Caddy sirve la PWA y hace proxy a `/api`).
- Viewport 390×844 y 1440×900, `Emulation.setDeviceMetricsOverride`.
- Mediciones de DOM (overflow, target sizes, fuentes) y cálculo de contraste WCAG 2.1 sobre la
  paleta real.
- Backend probado en vivo: alta de destinatario, cotización, evaluación de riesgo alto (95), radar
  (503), y los endpoints de gestión con la semilla.
