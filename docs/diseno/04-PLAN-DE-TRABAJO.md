# Plan de trabajo del frente de UI — Mándale

> Orden de ejecución del rediseño. Cada fase termina con criterios verificables: si un ítem no se
> puede comprobar en pantalla, no está terminado.
> El detalle de cada hallazgo vive en `01-CRITICA.md`; el sistema visual en `02-SISTEMA-DE-DISENO.md`;
> las pantallas en `03-MAPA-DE-PANTALLAS.md`.

---

## 0. Punto de partida (leer antes de estimar)

| Hecho | Consecuencia |
|---|---|
| La PWA existe: 6 pantallas, 3.815 líneas, flujo de envío completo | **No se parte de cero.** Se reordena y se arregla lo que ya funciona |
| 30 endpoints del contrato implementados | La UI puede trabajar contra el backend real desde el primer día |
| Identidad visual con carácter y contrastes medidos | El rediseño es una **evolución**: cambiar el acento, la tipografía y la navegación, no el mundo |
| La demo es móvil (390×844) | Todo se valida en ese viewport; el escritorio es secundario |
| El jurado instala la PWA | Icono, manifest y arranque en frío cuentan tanto como el home |
| CSP estricta (`script-src 'self'`) | Nada de CDN en runtime. Fuentes self-hosted. Iconos inline |
| Quedan 3 hallazgos que rompen la demo | Se arreglan **antes** de cualquier trabajo de diseño (§1) |

**Decisión de stack:** no se cambia. El router propio y la capa `api.ts` alcanzan para 6 rutas y 25
llamadas. Lo único que se agrega es `formato.ts` (montos y fechas) y, si se quiere, Vitest. Nada de
react-router, nada de TanStack Query: el costo de migrar supera el beneficio en el tiempo que queda.

---

## 1. Fase 0 — Apagar los incendios (medio día)

**Objetivo:** que la demo no se caiga. Son arreglos pequeños con impacto desproporcionado.

| # | Tarea | Criterio de aceptación |
|---|---|---|
| 0.1 | **Radar con respaldo local**: si el LLM no responde, devolver `_estafa_local` (`apps/ia/servicio.py:259-263`) | Con `GEMINI_API_KEY` vacía, el mensaje del falso reclutador devuelve `probable_estafa` en la UI |
| 0.2 | **Formato de dinero y fecha** en un módulo único: locale por país de `/api/me`, 2 decimales, 24 h, fechas relativas | `USD 1.941,50`, `16:36`, `Hoy`. Ningún número con 6 decimales en pantalla |
| 0.3 | **Total a pagar** en cotización y comprobante: un número que ya incluya la comisión | "Te descontamos USD 292,22" visible sin sumar |
| 0.4 | **Confirmar sin `localStorage`** (requiere backend, N7): la clave de idempotencia tiene que venir en `GET /envios/{id}` o `confirmar` debe aceptar una nueva; generarla en el cliente no funciona | Abrir un envío en otro dispositivo y poder confirmarlo |
| 0.5 | **Icono nuevo** (normal + maskable) y tipografía decidida (system stack o Fraunces self-hosted) | Instalada en un Android, el icono es el de la marca y no se recorta |
| 0.6 | **Asistente local sin falsos envíos** (N1/N2 de `05-VALIDACION-ASISTENTE.md`): un mensaje sospechoso pegado se clasifica como estafa antes de intentar un envío, y su texto se pasa a Radar | Pegar el mensaje del falso reclutador en el chat devuelve `probable_estafa`, no un borrador de 20 USD |

**Definición de terminado:** la demo corre completa sin clave de Gemini, sin números raros y sin
depender del navegador donde se creó el envío.

---

## 2. Fase 1 — De sitio web a app (1 día)

**Objetivo:** que en el teléfono se sienta una app, no una web encogida.

| # | Tarea | Criterio de aceptación |
|---|---|---|
| 1.1 | **Tab bar de 4** (Inicio · Enviar · Actividad · Radar) + perfil en el header | A 390 px no hay scroll horizontal en la navegación; targets ≥44 px |
| 1.2 | Redirecciones de rutas viejas (`/historial`, `/dinero`, `/seguridad`, `/ajustes`) | Los enlaces actuales siguen funcionando |
| 1.3 | **Tokens** de `02-SISTEMA-DE-DISENO.md` §12 en `tokens.css`; violeta → mandarina | Cambiar un token cambia toda la app; ningún color literal en componentes |
| 1.4 | Escala de radios y una sola elevación | No quedan 9, 10, 16, 18, 20 y 24 px mezclados |
| 1.5 | Skeletons con la forma final en Inicio, Actividad y Mi dinero | Nada aparece "de golpe"; no hay saltos de layout |
| 1.6 | `aria-current` + foco al `h1` al cambiar de pantalla; iconos SVG en lugar de emojis | Navegación con teclado y lector de pantalla sin callejones |

**Definición de terminado:** se puede navegar entre las 4 tabs con el pulgar, instalar la PWA y ver
el icono nuevo; ninguna pantalla se desliza de lado.

---

## 3. Fase 2 — La demo que gana (1-2 días)

**Objetivo:** que el guion del pitch (§5) corra completo y que la pantalla de riesgo se entienda sin
explicación oral.

| # | Pantalla | Alcance mínimo | Criterio de aceptación |
|---|---|---|---|
| 2.1 | **Inicio** | Saldo, resumen del mes, últimos 3 movimientos, banner de pausa | En 390 px se ve el total, el resumen y "Enviar" sin scroll |
| 2.2 | **Enviar fase 1** | Lista de destinatarios con historial + búsqueda + "Nuevo" | Mandar a Mamá son 2 toques, sin cambiar de país |
| 2.3 | **Enviar fase 2** | Monto + segmented `Envía / Recibe` | Se puede mandar "200 dólares" y "2.000 bolivianos" |
| 2.4 | **Enviar fase 3** | Rutas comparadas + comparador con banco + recarga | El ahorro se entiende sin explicación |
| 2.5 | **Riesgo** (`RiskPanel`) | Nivel explícito, señales con jerarquía, tres decisiones ordenadas (recomendada primero) | Con 800 USD se lee "riesgo alto" y "esperar/cancelar" sin dudar |
| 2.6 | **Resultado** | Completada / pausada con countdown / cancelada con "protegiste" | Compartir, enviar otro y volver al inicio |
| 2.7 | **Actividad** | Lista agrupada por día, filtros, detalle en sheet | Se encuentra el cobro duplicado en <10 s |
| 2.8 | **Radar** | Pegar + ejemplos + resultado con señales y "qué hacer" | Funciona sin Gemini (Fase 0) y se entiende en 5 s |

**Definición de terminado:** el guion §5 corre **dos veces seguidas** sin reiniciar nada más que los
datos.

---

## 4. Fase 3 — Producto y pulido (P2)

**Objetivo:** que el jurado que explora (y va a explorar) no encuentre el borde.

| # | Alcance | Criterio |
|---|---|---|
| 3.1 | Envío nivel medio: propósito sin default + recálculo visible | Responder "trabajo" sube el nivel y la UI lo muestra |
| 3.2 | `esperar` y `parcial` desde la pantalla de riesgo | Enviar una parte deja el resto pausado y ambas se ven en Actividad |
| 3.3 | Destinatarios como pantalla propia (lista + alta + detalle) | Crear uno nuevo lo deja seleccionado en el envío |
| 3.4 | Análisis: gasto por categoría, rendimiento, por destinatario | Tres visuales SVG, legibles en 390 px |
| 3.5 | Alertas de cobro duplicado en Inicio | Tocar la alerta lleva a los dos movimientos |
| 3.6 | Telegram con countdown y polling | Vincular en vivo, y si expira, regenerar |
| 3.7 | Modo oscuro con los tokens de §3.2 | Todas las pantallas, sin colores literales |
| 3.8 | Offline (`/offline.html` + último estado con sello de hora) | Modo avión: la app abre y no miente |
| 3.9 | Tests de lo que no puede romperse | `money()`, `date()`, máquina de estados del envío |
| 3.10 | `share_target` para Radar + plan B "Pegar" probado | Compartir desde WhatsApp abre el análisis |

---

## 5. Guion de demo (5 minutos, 7 pasos)

> Regla: **nunca se espera un proceso de 15 minutos en vivo**. La pausa se muestra como pantalla ya
> preparada; el camino feliz usa 200 USD (nivel bajo).

| # | Tiempo | En pantalla | Qué se dice |
|---|---|---|---|
| 1 | 0:00 | Inicio con el saldo y el hilo | "Valeria es freelancer en Buenos Aires. Cobra en dólares y le manda plata a su mamá en Bolivia." |
| 2 | 0:30 | Enviar → Mamá → USD 200 | "Elige a quién, cuánto. Sin formularios de banco." |
| 3 | 1:10 | Comparador de rutas | "Por QR llega en minutos con 0,50 USD de comisión. Por banco: 21 USD y tres días. Esa es la diferencia." |
| 4 | 1:50 | Evaluación nivel bajo → Confirmar | "Mándale revisa 11 señales antes de mover un peso. Acá no hay nada raro." |
| 5 | 2:30 | Éxito: "Mamá recibe Bs 1.392" | "Y el aviso le llega por Telegram, sin instalar nada." (mostrar el mensaje en el teléfono) |
| 6 | 3:00 | Enviar USD 800 a un contacto nuevo con cuenta pegada | "Ahora el caso que duele: alguien nuevo, un monto 4 veces más alto, y cuenta pegada." |
| 7 | 3:40 | Riesgo alto → Esperar / Parcial / Cancelar | "No la bloqueamos: le damos 15 minutos para pensarlo, la opción de mandar solo 100, o cancelar. Si cancela: 'protegiste 800 dólares'." |
| 8 | 4:20 | Radar: compartir el mensaje del falso reclutador desde WhatsApp | "Y si la estafa llega por WhatsApp, se comparte a Mándale y te dice por qué es estafa, en 3 segundos." |
| 9 | 4:50 | Cierre | "Mándale no es una billetera más: es la primera que te frena antes de que mandes plata a un desconocido." |

**Plan B por paso:** si falla el backend → mock local con los mismos datos; si falla el share del
teléfono → botón "Pegar" con el texto en el portapapeles; si falla Telegram → captura del mensaje
en el teléfono (una sola, preparada).

---

## 6. Pitch (5 diapositivas, 5 minutos)

| # | Diapositiva | Contenido | Criterio del jurado que ataca |
|---|---|---|---|
| 1 | El problema | Valeria manda 200 USD a Bolivia: 21 USD de comisión, 3 días, y un mensaje de un falso reclutador que casi le saca 800. | Impacto (30%) |
| 2 | La solución | Una app + un bot, con dos ideas: **envío seguro con pausa** y **radar de estafas**. | Impacto + Innovación (50%) |
| 3 | La demo | Los 7 pasos de arriba, en vivo. | Viabilidad técnica (20%) |
| 4 | Cómo está hecho | Django + Postgres con libro mayor, JWT en memoria, IA que **aconseja y no ejecuta**. | Viabilidad de implementación (20%) |
| 5 | Qué sigue | Belo ya tiene la licencia y los corredores; Mándale aporta la capa de confianza. | Implementación + Presentación (30%) |

La frase que tiene que quedar: **"la IA no mueve tu plata: te avisa antes de que la muevas"**. Es
exactamente la línea que el brief pide (y lo que deja el otro reto, banca agéntica, fuera).

---

## 7. Reto extra "Construye en Público"

Si el equipo va por el extra: tres publicaciones con evidencia real, no renders.

1. **"El hilo"** — el concepto de diseño y por qué una línea conecta origen y destino (adjuntar el
   antes/después del home).
2. **"Cómo frenamos una estafa en 3 segundos"** — el flujo de Radar con el ejemplo del falso
   reclutador (y la decisión de que la IA no ejecute nada).
3. **"La pausa de 15 minutos"** — por qué no bloqueamos la cuenta y qué pasa en esos 15 minutos
   (captura del countdown y del "protegiste USD 800").

Cada post necesita: una captura real de la app, una decisión explicada y un número.

---

## 8. Definición de terminado por pantalla (checklist)

No se declara una pantalla terminada por revisión de código. Se recorre:

- [ ] Se vio corriendo en 390×844 **y** 360×800, con contenido largo y con contenido vacío.
- [ ] Los 5 estados existen: cargando, con datos, vacío, error, sin conexión.
- [ ] El back no vuelve a un estado que ya no existe (después de confirmar, no se vuelve al monto).
- [ ] Todo target ≥44 px; foco visible con teclado; `Esc` cierra sheets.
- [ ] Montos con formato del locale, tabulares, sin aritmética en cliente.
- [ ] Contraste de cada texto medido contra el fondo real (no contra blanco).
- [ ] Con `prefers-reduced-motion`, no hay movimiento espacial.
- [ ] Con el backend caído, la pantalla no queda vacía: muestra el error con acción.
- [ ] La pantalla no hace más de las llamadas que necesita (revisar la pestaña Red).

---

## 9. Riesgos del plan

| Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|
| Backend llega tarde o incompleto | Alta | Alto | Mock local desde la Fase 0; la UI no espera. Contrato congelado como acuerdo. |
| El flujo de riesgo cambia (reglas del motor) | Media | Medio | Renderizar desde `riesgo.opciones`, nunca hardcodear los niveles. |
| `share_target` no funciona en el teléfono de la demo | Media | Alto | Plan B "Pegar" probado en el mismo dispositivo, y ejemplos de un toque. |
| Token vence durante el pitch | Media | Alto | Interceptor con promesa compartida + login 2 minutos antes de empezar. |
| Se intenta mostrar todo y no se termina nada | Alta | Alto | P0 cerrado antes de P1. Una pantalla sin sus estados no entra a la demo. |
| La identidad visual se diluye ("agreguemos un degradado") | Media | Medio | Los tokens son la única fuente de color; el acento no se negocia. |

---

## 10. Cómo se verifica (no se opina)

| Qué | Cómo |
|---|---|
| Instalable y offline | Lighthouse (PWA) + modo avión en el teléfono |
| Accesibilidad | `axe-core` en las 8 pantallas P0 + recorrido con teclado + VoiceOver/TalkBack en el envío |
| Contraste | Los ratios ya están medidos en `02-SISTEMA-DE-DISENO.md`; cualquier color nuevo se mide antes de entrar |
| Performance | Lighthouse móvil (LCP, CLS, TBT) contra el presupuesto de §11 |
| Flujo completo | Las dos pasadas del guion §5, cronometradas |
| Regresión visual | Captura de las 8 pantallas P0 al cerrar cada fase (carpeta `docs/diseno/evidencia/`) |

---

## 11. Presupuesto de performance

| Métrica | Presupuesto |
|---|---|
| JS inicial (gz) | ≤ 120 KB |
| CSS inicial (gz) | ≤ 15 KB |
| Fuentes | 1 archivo woff2 (≈38 KB) + system stack |
| LCP (móvil, 4G) | ≤ 2,0 s |
| CLS | < 0,02 |
| Flujo de envío | 60 fps sostenidos; solo `transform`/`opacity` |

---

## 12. Orden de ataque sugerido (si el tiempo aprieta)

1. Radar con respaldo local (15 min, recupera la función que gana el 20% de innovación).
2. Formatos de monto/fecha + total a pagar (medio día, se nota en cada pantalla).
3. Tab bar + targets de 44 px (medio día, cambia la percepción de "app").
4. Pantalla de riesgo con nivel y decisiones ordenadas (el corazón de la demo).
5. Lista de destinatarios como fase 1 del envío.
6. N+1 fuera, skeletons y estados vacíos.
7. Icono + tipografía.
8. Todo lo demás (P2).

Nunca al revés: un login perfecto con un home vacío no gana nada, y un radar que devuelve 503 pierde
la única función que ningún otro equipo va a tener.
