# Rediseño implementado — validación final

> Rama `feat/fase-0-ui` · PR [#1](https://github.com/R4venSlayer/belo-hackaton-demo/pull/1)
> Base: `main` `8e2ad19`. Validado el 2026-11-28 en 390×844 y 360×800, claro y oscuro.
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
| Pruebas | 9 pruebas de formato con el runner nativo de Node |

---

## 2. Validación automática

| Qué | Cómo | Resultado |
|---|---|---|
| Tipos | `npm run typecheck` | ✅ |
| Build | `npm run build` | ✅ (≈294 KiB precache) |
| Pruebas | `npm test` | ✅ 9/9 |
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
| `01-inicio.png` | Inicio | saldo en Fraunces, cuentas/tasa, resumen del mes, destinatarios, ahorro, alerta y últimos envíos |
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

El veredicto de Radar se validó con una respuesta simulada del endpoint (la API real sigue en 503
sin Gemini; ver §5). La captura incluida es el estado inicial, no un veredicto inventado.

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

## 5. Pendientes (no son de frontend)

| Tarjeta | Qué falta | Dueño |
|---|---|---|
| MND-001 / MND-032 | Devolver la regla local de Radar y no convertir un mensaje sospechoso en envío | Backend |
| MND-003 | `total_debitado_usd` en cotizar/confirmar/resumen | Backend |
| MND-012 | `estado`, `monto_destino`, `moneda_destino` y `ruta` en `/me/movimientos` para quitar el N+1 de Inicio sin perder el monto destino | Backend |
| MND-004 | Clave de idempotencia en `GET /envios/{id}` o aceptar una nueva al confirmar | Backend |
| MND-030 | Sembrar el dispositivo de la demo como confiable | Datos |
| MND-025 | Pruebas de la máquina de estados del envío (el formato ya está cubierto) | Frontend |

**Nota de integración:** el `main` local tiene commits de infraestructura sin subir (`77fa2ba`,
`4988e9f`) que tocan `App.tsx` y `style.css`. La pista de acceso del jurado ya se portó a esta rama
para no perderla; al integrar esos commits habrá que quedarse con la versión de esta rama para el
login y el resto de la UI.

---

## 6. Cómo reproducir

```bash
cd frontend
npm run typecheck && npm test && npm run build
```

La app se sirvió en `http://localhost:8095` (Caddy de pruebas sobre el `dist` de la rama), con el
stack de `infra/`. El puerto 80 del host estaba ocupado por otro proyecto; por eso se usó 8095 y
`infra/compose.local.yml` (no versionado).

**Credenciales de la demo:** `valeria@demo.mandale.test` + la contraseña de `infra/env/app.env`.
El build del jurado muestra la pista de acceso solo cuando se compila con `infra/desplegar.sh`.
