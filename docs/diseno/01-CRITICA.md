# Crítica de producto, UI y UX — Mándale

> Revisión sobre `main` (`3029d5f`, merge de `feat/modelo-datos`), con el stack completo corriendo
> en local (Postgres + Django + Caddy + PWA) y los datos de la semilla.
> Pantallas capturadas a 390×844 y 1440×900 en `docs/diseno/evidencia/`.
> Método: Impeccable (crítica + sistema) y Appllama (fidelidad nativa, navegación, motion),
> adaptados a una PWA.

---

## 0. Veredicto en una línea

**Hay producto y tiene carácter. El problema no es el color: es que la app está diseñada como un
sitio de escritorio que se encoge en un teléfono, y que la función que gana el reto —el envío
seguro— está enterrada en una pantalla de trámite.**

El trabajo de las últimas 24 horas cambió el diagnóstico: ya no hay que inventar una interfaz, hay
que **reordenar la que existe**. Eso es más barato, más rápido y más honesto que un rediseño total.
Este documento dice qué conservar, qué mover y qué arreglar, con evidencia medida.

---

## 1. Qué existe hoy (medido, no estimado)

| Pieza | Estado | Evidencia |
|---|---|---|
| PWA | **3.815 líneas** en 10 archivos, 8 pantallas + asistente flotante | `frontend/src/*` |
| Pantallas | Login, Inicio, Enviar, Seguimiento/Comprobante, Historial, Mi dinero, ¿Es estafa?, Ajustes, Chat | `App.tsx:459-478` |
| Backend | **30 endpoints** del contrato implementados | `backend/apps/*/urls.py` |
| Base de datos | Esquema completo + semilla cargada (144 operaciones, 153 asientos) | log de arranque |
| Riesgo | Motor con reglas, niveles y opciones; probado: 800 USD a contacto nuevo = **95 puntos, alto** | `POST /api/envios/evaluar` |
| Build | `index.js` 270,8 KB + `index.css` 12,6 KB (**≈324 KB sin comprimir**) | `docker run infra-web du /srv` |
| Identidad | Papel crema `#f8f7f2`, tinta `#202441`, violeta `#6740d1`, indigo `#282343`, ilustración de globo/avión/ticket | `style.css:1-11` |
| Tipografía | **Inter declarada pero nunca cargada** (no hay `@font-face` ni `<link>`) | `style.css:2` |
| Iconos PWA | **Siguen siendo los placeholders teal de 2 colores** (192 y 512) | medido con PIL: `(15,118,110)` + blanco |

**Cobertura funcional:** cada endpoint de la PWA tiene su pantalla; los únicos sin UI son los del bot
(`/ia/interpretar`, `/telegram/confirmar`), que por contrato no le corresponden. El flujo de envío
completo (cotizar → evaluar → propósito → pausa / parcial → confirmar → comprobante) **existe y
funciona**. Eso es más de lo que tiene la mayoría de los equipos a esta altura.

---

## 2. Lo que está bien (y no hay que tocar)

Crédito donde corresponde, porque define qué se conserva:

1. **La identidad es propia y no es slop.** Nada de gradiente morado genérico, glassmorphism ni
   confeti. Hay una dirección editorial real: papel cálido, tinta, ilustración de globo con avión y
   ticket, titular grande con serif implícita. Se distingue de cualquier plantilla.
2. **El contraste está medido y pasa.** Verifiqué los 16 pares del sistema: el más bajo es 5,77:1
   (`--muted` sobre papel). No hay un solo texto por debajo de AA. Eso es raro y es un activo.
3. **La seguridad está implementada como dice el contrato:** token de acceso en memoria, refresh
   por cookie, renovación anticipada 60 s antes, **promesa compartida** para no invalidar la sesión
   con dos renovaciones en paralelo, y reintento único (`api.ts:74-109`).
4. **Idempotencia real en el flujo:** la clave se genera al cotizar, se rota al cambiar monto, ruta,
   recarga o mensaje, y el botón se bloquea al primer toque (`Transfer.tsx:110-115`, `159-220`).
5. **`X-Dispositivo` persistido** con `crypto.randomUUID()` (`api.ts:6-17`) — el contrato lo exige y
   está.
6. **La UI renderiza opciones del backend** para el riesgo (`opciones`, `monto_parcial_max_usd`), en
   vez de hardcodear los niveles (`Transfer.tsx:887-919`). Es la decisión correcta.
7. **El sello "Entorno de simulación · Sin dinero real"** en todas las pantallas. Honestidad de
   producto, y el jurado lo agradece.
8. **El asistente flotante con borrador de envío** (`/ia/interpretar-envio` + `/ia/interpretar`) es
   una idea fuerte y poco común: pegar el mensaje de alguien y que la app prepare el envío. Es la
   semilla de la mejor demo posible.

---

## 3. Los 10 hallazgos que cuestan más nota

### P0-1 · Es un sitio de escritorio encogido a un teléfono

Medido a 390×844 en Inicio:

| Medición | Valor | Estándar |
|---|---|---|
| Navegación | **6 enlaces en una fila** con `scrollWidth 400` dentro de 358 px | 4 tabs fijas |
| Alto de los enlaces de nav | **33 px** | ≥44 px |
| Alto de "Salir" / "Ver historial" | 36 px | ≥44 px |
| Nav + header | 64 px + fila de nav + fila de "Demo/Salir" | 56 px + tab bar de 64 px |
| Ancho de contenido | 358 px con `main` a `calc(100% - 32px)` | correcto |
| Ilustración del saldo | 136×117 px encima del bloque, no del texto | — |

El diseño asume 1.130 px (`style.css:59`), y en el teléfono la barra superior se convierte en tres
filas: marca, "Demo/Salir" y una nav que se desliza horizontalmente. **En la demo, el jurado va a
ver un menú que se arrastra con el dedo.** Eso se lee como "web app", no como producto.

El `@media (max-width: 760px)` existe y está cuidado (hero de 265 px, arte a 0,65), pero resuelve el
*encogimiento*, no la *arquitectura*: no hay tab bar, no hay navegación por pulgar, y "Ajustes"
compite en la misma fila con "Enviar".

**Fix:** tab bar de 4 (Inicio · Enviar · Actividad · Radar) + perfil en el header, como está
especificado en `03-MAPA-DE-PANTALLAS.md` §1. Es el cambio con mejor relación esfuerzo/impacto de
todo el informe.

### P0-2 · La pantalla de riesgo no dice que hay riesgo

Abrí el caso que el contrato usa como ejemplo (800 USD, destinatario nuevo, cuenta pegada, 3
cambios de pestaña). El backend respondió **puntaje 95, nivel alto, 5 señales**. La UI mostró:

- Título: **"Revisa tu envío."** (idéntico al caso normal).
- Las 5 señales como **5 cajas `info` idénticas**, una debajo de otra, sin nivel, sin jerarquía y
  sin la palabra "alto" en ningún lado.
- Acciones: "Enviar parte y pausar el resto" (botón), **"Iniciar pausa de seguridad" (primario,
  violeta)**, y **"Cancelar envío" como enlace al final**.
- Los tres botones finales se pegan sin separación: *"Cancelar envíoConsultar estado"*.

El orden de las acciones está invertido respecto de la seguridad: **la acción más segura (cancelar)
es la menos visible**, y la pausa —que es la recomendada por el motor— se ve como la principal sin
explicar qué pasa en esos 15 minutos. Un jurado que no leyó el contrato no entiende que esto es
"protección": parece un formulario con advertencias.

**Fix:** un componente `RiskPanel` (ver `02-SISTEMA-DE-DISENO.md` §7) con nivel explícito, señales
con marca visual, y las tres decisiones al mismo nivel con la recomendada primero y el tiempo
explicado en palabras ("Podrás confirmar a las 14:32").

### P0-3 · "¿Es estafa?" devuelve 503 aunque la regla local acierta

La función estrella del reto **no funciona sin `GEMINI_API_KEY`**. Probado en vivo:

```
POST /api/ia/analizar-estafa  →  503 servicio_no_disponible
UI: "No pudimos analizar el mensaje ahora…" (respaldo genérico)
```

Pero el backend **sí tiene** un analizador por reglas, y acierta:

```
_estafa_local("…paga hoy 200 USD por la capacitación…")
→ {'veredicto': 'probable_estafa', 'tipo': 'falso_reclutador',
   'senales': ['Oferta de trabajo que pide pagar: …'], 'que_hacer': '…'}
```

El código calcula `local`, y cuando el LLM no responde **lanza `ServicioNoDisponible` y descarta el
resultado local** (`apps/ia/servicio.py:259-263`). Es un `if` de tres líneas lo que separa la demo
de tener radar o no tenerlo.

**Fix (P0, 15 minutos):** si `crudo is None`, devolver `local` con una nota de que se usó el
respaldo. El contrato ya prevé la caída del servicio; lo que no prevé es tirar la respuesta que ya
se calculó.

### P0-4 · El monto que sale de la cuenta no es un número

En la cotización y en el comprobante:

```
Cuánto pagas      291,72 USD + comisión
Comisión          0,5 USD
```

El total (292,22 USD) **no aparece en ninguna parte**. La persona tiene que sumar dos números con
formatos distintos (dos decimales vs. uno) para saber cuánto le van a descontar. En un producto de
dinero eso es el dato más importante de la pantalla.

**Fix:** un solo número protagonista ("Te descontamos **USD 292,22**"), con el desglose debajo en
letra chica.

### P0-5 · Formatos: es-CO fijo, decimales inconsistentes y fechas de escritorio

`money()` y `date()` están fijas a `es-CO` (`api.ts:201-210`) — Valeria es argentina. Resultado real
en pantalla:

| Dónde | Se ve | Debería |
|---|---|---|
| Saldo | `1.941,5 USD` | `USD 1.941,50` |
| Comisión | `0,5 USD` | `USD 0,50` |
| Tasa | `1 USD = 6,855948 BOB` | `1 USD = 6,86 BOB` |
| Alerta | `en 2026-11` | `en noviembre` |
| Pausa | `04:36 p. m.` | `16:36` |
| Rendimiento | `+21.95%` | `+21,95 %` |
| Fecha | `18 de nov de 2026` | `18 nov` (y "Hoy"/"Ayer") |

El backend manda `month` como `YYYY-MM` y la tasa con 6 decimales (correcto para cálculo), pero la
UI **no decide cuántos mostrar**. En una demo de plata, un monto con un decimal se lee como un bug.

**Fix:** `Intl.NumberFormat` con el locale del país de la persona (`/api/me` ya trae `pais`), 2
decimales para montos, 2-4 para tasas, 24 h, y fechas relativas. Un solo módulo `formato.ts`.

### P0-6 · El modo "envío en USD" es inalcanzable

El contrato tiene `modo: "envia" | "recibe"`. La UI inicializa `mode = "recibe"` y **el selector
solo se renderiza si hay un borrador del chat** (`Transfer.tsx:279-310`). Por el camino normal, la
persona **siempre cotiza por monto de destino** y nunca puede decir "quiero mandar 200 dólares".

Probado: con el formulario normal no existe ningún control para cambiar de modo; el resumen muestra
"200 COP" cuando se escribe 200, sin forma de interpretarlo como USD.

**Fix:** segmented control `Envía | Recibe` arriba del monto (componente ya especificado).

### P0-7 · N+1 en el inicio y en el historial

Inicio, medido en la pestaña Red con 4 filas: **10 peticiones**, de las cuales **4** son
`GET /api/envios/{id}` — una por fila, para leer estado y resumen (`App.tsx:185-191`). El historial
hace lo mismo con 12 filas.

En 3G/4G de hackatón eso es un inicio que tarda y una lista que aparece de a pedazos. Además el
backend ya devuelve todo lo necesario en `/me/movimientos`: la UI va a buscar de nuevo lo que tenía.

**Fix:** pintar la fila con el objeto de la lista (`descripcion`, `monto_usd`, `estado`); pedir el
detalle solo al abrir. Si falta algún campo, es un cambio de serializer, no 12 llamadas.

### P0-8 · La libreta de contactos no existe como pantalla

No hay lista de destinatarios. En "Enviar", el destinatario es un `<select>` **filtrado por país**,
y el país por defecto es **Colombia**. Valeria tiene a Mamá (BO) y Carlos (PE): al abrir la pantalla,
el selector dice "Nuevo destinatario" y hay que llenar nombre, cuenta y método a mano.

El flujo más común del producto —"mandarle a alguien que ya le mandé"— está a dos selects de
distancia, uno de los cuales hay que cambiar primero para que aparezca la persona.

**Fix:** fase 1 del envío = lista de destinatarios con historial ("Mamá · 11 envíos") + búsqueda +
"Nuevo". El país se deduce del contacto. Es la pantalla que más rápido se entiende en una demo.

### P0-9 · El comprobante es un callejón sin salida

Después de confirmar:

- Título "El dinero llegó." y debajo "✓ Dinero acreditado" (dos veces lo mismo).
- Referencia: `728d957e-bd7c-4fa6-8f6b-e383fd4c507c` (UUID crudo, sin acortar ni copiar).
- Acciones: "Consultar estado" y el "‹ Volver" del header.
- **No hay "compartir", no hay "enviar otro", no hay vuelta al inicio explícita.**

El momento emocional del producto (el dinero llegó) se resuelve con una tabla de datos.

**Fix:** comprobante con el monto destino en grande, "Mamá recibe Bs 2.000", botón **Compartir**
(`navigator.share`), "Enviar otro" y "Listo" (vuelve al inicio con `replace`).

### P0-10 · Los activos de marca no coinciden con el producto

- **Icono de la app:** sigue siendo el placeholder teal (`#0F766E`) de una letra, mientras la app es
  violeta/indigo. Es lo primero que ve el jurado al instalar.
- **`purpose: "any maskable"`** sobre un icono con el arte casi al borde: en Android se va a recortar.
- **Inter no se carga:** `font-family: Inter` sin `@font-face` ni `<link>`. En el Mac del equipo se
  ve bien si está instalada; **en el teléfono de la demo cae a Arial/Roboto** y cambian los anchos,
  los saltos de línea y el ritmo.

**Fix:** icono nuevo (normal + maskable con 20% de margen), cargar una tipografía de verdad o
declarar el system stack a propósito.

---

## 4. Hallazgos P1 (arreglar antes del pitch si hay tiempo)

| # | Hallazgo | Evidencia | Fix |
|---|---|---|---|
| 1 | Confirmar depende de `localStorage` | `Tracking.tsx:616` — `rec = records(user.id).find(...)`; el botón de confirmar exige `rec` | **Requiere backend** (N7, `05-VALIDACION-ASISTENTE.md`): `_verificar_clave` rechaza una clave nueva y `GET /envios/{id}` no la devuelve. La opción «clave nueva» no funciona |
| 2 | "Confirmar antes de 04:36 p. m." | `Transfer.tsx:815-825` — calculado sobre la hora local del registro | Usar `disponible_desde` del backend y 24 h |
| 3 | Diferencia de 2 centavos como alerta | "Pediste 2.000 BOB… actualizó a 2.000,02 BOB" | Umbral (>0,5% o >0,25 USD) o mostrar el nuevo monto sin drama |
| 4 | Propósito preseleccionado en "familia" | `Tracking.tsx:610` | Sin selección inicial; el propósito es una respuesta, no un default |
| 5 | "Editar y volver a cotizar" cancela la operación | `Tracking.tsx:723-737` | Reabrir el formulario con los datos, sin cancelar hasta confirmar el nuevo |
| 6 | Sin estados de carga con forma | "Consultando…" en texto; listas que crecen | Skeletons con la forma final |
| 7 | Sin estado sin conexión | No hay detección de `offline` | Banner + acciones de dinero deshabilitadas con motivo |
| 8 | Textos de error genéricos | `message()` cae a "El servicio no respondió" | Usar `mensaje` del contrato y agregar la acción |
| 9 | Emojis en el chrome | `💬` del FAB, `✓` y `◷` de estado | Iconos SVG (4 archivos) |
| 10 | Sin `aria-current` ni foco al cambiar de pantalla | `App.tsx:428-439`; no hay `focus()` tras navegar | `aria-current="page"` + foco al `h1` |
| 11 | Sin modo oscuro | — | Tokens ya definidos en `02` §3.2 |
| 12 | Sin `share_target` | `vite.config.ts` | Manifest + ruta `/radar?texto=` |
| 13 | Sin tests ni lint | `package.json` | Vitest para formato de montos y máquina de estados |
| 14 | Router propio | `api.ts:227-231` (`pushState` + evento `popstate` a mano) | Aceptable para 6 rutas; documentar el límite |

---

## 5. Evaluación heurística (Nielsen, 0-4)

| # | Heurística | Puntaje | Evidencia |
|---|---|---|---|
| 1 | Visibilidad del estado | 3 | "Consultando…", botones deshabilitados, estados de operación. Falta esqueleto y progreso del flujo |
| 2 | Lenguaje del mundo real | 2 | "Monto de destino", "Dinero acreditado", UUID como "Referencia" |
| 3 | Control y libertad | 2 | Hay volver y cancelar; "Editar" cancela sin avisar; sin deshacer |
| 4 | Consistencia | 2 | Sistema visual coherente, pero formatos de monto/hora/fecha inconsistentes entre sí |
| 5 | Prevención de errores | 2 | Validación de servidor y bloqueo de doble toque; default de propósito y de país empujan al error |
| 6 | Reconocer > recordar | 2 | Selects en vez de lista visible; sin búsqueda |
| 7 | Flexibilidad y eficiencia | 1 | Sin modo envío USD, sin búsqueda, sin filtros de historial, sin atajos |
| 8 | Estética y minimalismo | 2 | Con carácter, pero "Mi dinero" es un muro de 7 secciones seguidas |
| 9 | Recuperación de errores | 2 | Mensajes con reintento en algunas pantallas; genéricos en otras |
| 10 | Ayuda | 1 | El bloque "Cómo funciona" de Radar es bueno; el resto no explica nada |
| | **Total** | **19/40** | |

**Lectura:** el sistema está a mitad de camino. Lo que falta no es más diseño: son **estados** y
**jerarquía**. Con los P0 arreglados, esta app sube a ~30/40 sin cambiar el mundo visual.

---

## 6. Auditoría de estados

| Pantalla | Cargando | Vacío | Error | Sin conexión | Sesión vencida |
|---|---|---|---|---|---|
| Login | ✅ texto | — | ✅ notice | ⚠️ genérico | — |
| Inicio | ✅ texto | ⚠️ una línea | ✅ + reintentar | ❌ | ✅ evento global |
| Enviar | ✅ texto en botón | ⚠️ select vacío | ✅ | ❌ | ✅ |
| Seguimiento | ❌ "Consultando envío…" sin forma | — | ✅ | ❌ | ✅ |
| Historial | ✅ texto | ⚠️ una línea | ✅ | ❌ | ✅ |
| Mi dinero | ❌ sin indicador global | ⚠️ textos sueltos | ✅ | ❌ | ✅ |
| ¿Es estafa? | ✅ | ✅ copy inicial | ✅ fallback | ❌ | ✅ |
| Ajustes | ✅ "Consultando…" | — | ✅ | ❌ | ✅ |

**Sin conexión: 0 de 8.** Es el estado que más se va a ver en un salón de hackatón con wifi malo.

---

## 7. Accesibilidad (medido)

| Requisito | Estado | Evidencia |
|---|---|---|
| Contraste | ✅ **Pasa** (mínimo 5,77:1 en 16 pares medidos) | cálculo WCAG sobre `style.css` |
| Targets ≥44 px | ❌ Nav 33 px, "Salir" 36, "Ver historial" 36 | medición DOM a 390 px |
| Foco visible | ✅ `:focus-visible` 3 px violeta | `style.css:48` |
| Navegación por teclado | ⚠️ Funciona, pero sin foco al cambiar de pantalla ni `aria-current` | `App.tsx:428` |
| Lectores de pantalla | ⚠️ `role="status"`/`alert` en varios lugares; montos sin `aria-label` completo; FAB con emoji | `Chat.tsx`, `Status` |
| Movimiento reducido | ❌ Sin `prefers-reduced-motion` | `style.css` |
| Zoom 200% | ⚠️ Sin probar; `clamp()` ayuda, la nav se rompe antes | — |
| Formularios | ✅ `label` real, `inputMode="decimal"`, `autocomplete` correcto | `App.tsx:118-141` |

**Veredicto:** el color está resuelto (raro y valioso); lo que falta es tamaño de toque, foco y
semántica. Son 2 horas de trabajo, no un rediseño.

---

## 8. Performance

| Métrica | Medición | Comentario |
|---|---|---|
| JS inicial | 270,8 KB (≈ 85-90 KB gz) | Dentro del presupuesto de 120 KB gz |
| CSS | 12,6 KB | Bien |
| Peticiones al inicio | **10** (4 son N+1) | Ver P0-7 |
| Fuente | 0 bytes (Inter no se carga) | El texto cambia de forma en el teléfono |
| CLS | Riesgo medio: el saldo pasa de "—" a `1.941,5 USD` sin reservar ancho | Reservar caja |
| Listas | Sin virtualización, paginación por cursor | Correcto para el volumen de la demo |

---

## 9. Técnico (frontend)

| Hallazgo | Impacto | Recomendación |
|---|---|---|
| `localStorage` (`mandale.envios.*`) se mezcla con la API como si fuera fuente de verdad | El inicio muestra envíos que el backend no conoce; en otro dispositivo desaparecen | Es una muleta de demo: mantenerla solo para el comprobante recién creado y marcarla como tal |
| `records()` sin límite de usuario en el logout | Datos del envío quedan en el navegador tras "Salir" | Limpiar `mandale.envios.<id>` al cerrar sesión |
| Router propio con `pushState` + evento | 6 rutas, funciona; sin 404, sin scroll restoration | Documentarlo; no migrar a react-router ahora |
| `mode`, `country`, `selected` con reglas cruzadas | Tres estados que se resetean entre sí (`Transfer.tsx:335-343`, `94-102`) | Un solo objeto `draft` con un reducer |
| Sin lint ni tests | Un refactor rompe la demo sin aviso | Vitest: `money()`, `date()`, máquina de estados del envío |
| Duplicación de tipos | `Op`, `Quote`, `Dest` en `api.ts`; `Movement` en `Money.tsx` | Un `types.ts` generado desde el OpenAPI (`/api/schema`) |

---

## 10. Los 5 riesgos de demo

1. **Radar sin clave** (P0-3): la función que se quiere mostrar devuelve 503. *Arreglo de 15 min.*
2. **Navegación que se arrastra** (P0-1): en el teléfono, la barra de 6 enlaces se desliza.
3. **Confirmar depende del navegador** (P1-1): si la demo se hace desde otro dispositivo, el botón
   no aparece y la operación queda colgada.
4. **Números raros** (P0-5): `1.941,5 USD` y `6,855948` en la pantalla del pitch.
5. **La pausa de 15 minutos** (por diseño): el guion debe mostrar la pantalla de pausa ya preparada,
   no esperarla.

---

## 11. Qué se conserva y qué se reemplaza

La dirección propuesta en `02-SISTEMA-DE-DISENO.md` **no es un borrado**: es una evolución.

| Se conserva | Se reemplaza | Por qué |
|---|---|---|
| Papel crema + tinta + bordes de 1 px | El violeta `#6740d1` por **mandarina `#FF5A1F`** | El violeta es exactamente el territorio de Belo (el sponsor). La decisión del equipo fue identidad propia; el acento es lo único que hay que mover para lograrlo |
| La ilustración del globo/avión/ticket | Su protagonismo (pasa a un uso puntual, no en cada pantalla) | Compite con el saldo y ocupa el 40% del hero en móvil |
| La escala tipográfica grande | Inter (no cargada) por **system stack + Fraunces** en cifras héroe | Coherencia real entre Mac y teléfono, y una serif que hace que el dinero se lea como titular |
| El sistema de tarjetas con borde | La densidad de "Mi dinero" | 7 secciones seguidas sin jerarquía |
| El tono de copy (cercano, sin jerga) | Los formatos de monto/fecha | Ver P0-5 |
| Las 6 rutas y el flujo de riesgo | La navegación superior por una **tab bar** | Ver P0-1 |
| El asistente flotante | Su icono emoji | Es una idea fuerte; necesita forma de producto |

El detalle completo (tokens, componentes, motion, copy) está en `02-SISTEMA-DE-DISENO.md`, que
incluye una sección de migración desde los valores actuales.

---

## 12. Orden de ataque (resumen ejecutable)

1. **Radar con respaldo local** (15 min, gana el 20% de innovación).
2. **Tab bar + targets de 44 px** (medio día, cambia la percepción de "app").
3. **Pantalla de riesgo real** (`RiskPanel`: nivel, señales, tres decisiones).
4. **Un solo número para lo que pagas** + formatos de monto/fecha.
5. **Lista de destinatarios** como fase 1 del envío.
6. **N+1 fuera** y skeletons.
7. **Icono + tipografía** (activos de marca).
8. Todo lo demás (P1) si el tiempo alcanza: `04-PLAN-DE-TRABAJO.md` §3.

---

## 13. Lo que NO hay que hacer

- **Reescribir la app en otra stack.** `docs/FASES.md` propone un frontend **Angular** para la fase
  4. Si eso sigue en pie, cualquier trabajo de UI en React se tira. **Decisión abierta que hay que
  cerrar hoy** (ver `PENDIENTES.md`): para el hackatón, React es lo que existe y funciona.
- **Cambiar todo el mundo visual.** La base es buena; el problema es la arquitectura.
- **Agregar una librería de componentes** (MUI/Chakra): 24 KB+ y se pierde la identidad.
- **Un wizard de 5 pasos** para el envío: la evaluación de riesgo no es un paso, es una decisión.
- **Rojo para el riesgo alto.** El rojo es para errores del sistema.
- **Más pantallas.** Hay que quitarle secciones a "Mi dinero", no agregarle.

---

## 14. Qué sigue

- `02-SISTEMA-DE-DISENO.md` — sistema objetivo + tabla de migración desde el actual.
- `03-MAPA-DE-PANTALLAS.md` — IA, 18 pantallas con estados, flujos y matriz contrato → pantalla.
- `04-PLAN-DE-TRABAJO.md` — fases, criterios, guion de demo y de pitch.
- `PENDIENTES.md` — decisiones que necesitan al equipo o un cambio de contrato.
- Tablero `mandale` — cada hallazgo como tarjeta priorizada.
