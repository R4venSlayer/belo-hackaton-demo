# Sistema de diseño — Mándale

> Dirección visual para la PWA **a partir de lo que ya existe**. No es un mundo nuevo desde cero:
> el equipo ya construyó una identidad editorial (papel, tinta, violeta, ilustración de globo) con
> contrastes medidos y buen gusto. Lo que sigue conserva esos huesos y cambia lo que hoy le impide
> ser un producto móvil: el acento, la tipografía real, la navegación y la jerarquía.
> Stack: React 19 + Vite 8 + CSS Modules. Mobile-first (360–430 px), con adaptación a tablet y
> escritorio.

---

## 0. Migración desde el sistema actual (leer primero)

| Pieza | Hoy | Objetivo | Tipo de cambio |
|---|---|---|---|
| Fondo | `#f8f7f2` / `#fffefa` | `#F7F3EC` / `#FFFDF9` | Ajuste fino (misma familia cálida) |
| Tinta | `#202441` (azulado) | `#14120E` (cálido) | Reemplazo |
| Acento | Violeta `#6740d1` | **Mandarina `#FF5A1F`** | Reemplazo (el violeta es el territorio de Belo) |
| Secundario de marca | Indigo `#282343` | Tinta `#14120E` | Reemplazo |
| Estados | verde `#247054`, ámbar `#875414`, rojo `#b3261e` | `#0E6B4F`, `#8A5A00`, `#A72A1B` | Ajuste (ya pasan AA) |
| Tipografía UI | `Inter` **no cargada** | System stack (0 KB) | Reemplazo |
| Cifras héroe | System bold | **Fraunces** self-hosted | Nuevo |
| Navegación | 6 enlaces en fila | Tab bar de 4 + perfil | Reestructura |
| Ilustración | Globo/avión/ticket en el hero del saldo | Se conserva como pieza puntual (login, vacíos) | Reducción |
| Radios | 9-24 px mezclados | Escala única (14/20/28/pill) | Normalización |
| Sombras | `0 10px 28px` en FAB, `0 20px 70px` en diálogo | Una sola elevación (sheet) | Reducción |
| Emojis en chrome | `💬`, `✓`, `◷`, `✦`, `✧` | Iconos SVG | Reemplazo |

**Regla de la migración:** los tokens nuevos entran en `tokens.css`; ningún componente cambia de
color con un valor literal. Así el cambio de violeta a mandarina es una línea, no una cacería.

---

## 1. El concepto: **el hilo**

Mándale mueve plata **entre dos personas**. Todo el producto se puede leer como un hilo que sale
de un bolsillo y llega a otro. Ese hilo es la marca, el motivo gráfico y el modelo mental.

No es una idea importada: **ya está en el login actual**. El ticket dice `Origen USD ········· ✈
········· Destino COP` (`App.tsx:104-112`). Ese renglón punteado con el avión es el hilo. Lo que
falta es convertirlo en sistema: hoy es decoración de una pantalla, y debería ser el mismo elemento
en siete lugares.

| Momento | Qué hace el hilo | Significado |
|---|---|---|
| Home | Un trazo fino conecta las cuentas (ARS → USD) y el total | "tu plata, conectada" |
| Enviar | El hilo crece desde el origen hasta el destino mientras se completa el flujo | "está viajando" |
| Evaluación de riesgo | El hilo se tensa | "algo no cierra" |
| Pausa de seguridad | El hilo se **anuda** y queda quieto junto a un contador | "acá se detuvo a tiempo" |
| Cancelación | El hilo vuelve en curva al origen | "no se perdió nada" |
| Éxito | El hilo llega, se completa con un punto | "entregado" |
| Radar | El hilo se corta antes de salir | "lo detectamos antes" |

Nada de esto es decoración gratuita: es el mismo elemento (un `<path>` SVG de 1,5 px con
`stroke-dasharray`) reutilizado en 7 lugares, con un solo lenguaje de movimiento. Es barato de
implementar y es lo que hace que la demo se recuerde.

**Regla:** el hilo nunca es un loader girando. Es una línea que avanza o se detiene. Si hay que
esperar, espera el hilo.

---

## 2. Principios de diseño

1. **La plata se lee como un titular, no como una base de datos.** Montos grandes, jerarquía clara,
   cifras tabulares. Un solo número protagonista por pantalla.
2. **Calma con evidencia.** La app nunca grita. Cuando hay riesgo, no cambia a rojo: cambia la
   jerarquía, el tiempo y las opciones. El rojo se reserva para fallas del sistema.
3. **Un acento, gastado donde está el dinero.** La acción primaria y el dinero en movimiento. Nada
   más.
4. **Cada estado es una pantalla, no un `if`.** Vacío, cargando, error, sin conexión y pausa son
   parte del producto y se diseñan antes que el camino feliz.
5. **Native feel, no app-nativa.** 44 px de toque, sheets con arrastre, back del sistema, sin
   scroll horizontal, sin hover como única afordancia, tipografía del sistema en el chrome.

---

## 3. Color

### 3.1 Tema claro (por defecto)

| Token | Valor | Uso | Contraste medido |
|---|---|---|---|
| `--tinta-900` | `#14120E` | Texto principal, fondo de botón secundario | 16,91:1 sobre papel ✓ |
| `--tinta-700` | `#2B2621` | Títulos alternos | — |
| `--tinta-600` | `#57514A` | Texto secundario, subtítulos | 7,08:1 ✓ |
| `--tinta-400` | `#8A817A` | Metadatos ≥18 px, placeholders, iconos inactivos | 3,45:1 (solo grande/decorativo) |
| `--papel` | `#F7F3EC` | Fondo de la app | — |
| `--superficie` | `#FFFDF9` | Tarjetas, sheets, inputs | — |
| `--linea` | `#E4DCCE` | Bordes de 1 px, separadores | — |
| `--acento` | `#FF5A1F` | **Mandarina.** Botón primario, punto del hilo, estado activo | 6,0:1 con tinta ✓ |
| `--acento-700` | `#C63A0C` | Acento como **texto** sobre papel | 4,73:1 ✓ |
| `--positivo` | `#0E6B4F` | Dinero que entra, confirmaciones | 5,87:1 ✓ |
| `--negativo` | `#A72A1B` | Dinero que sale, errores de formulario | 6,35:1 ✓ |
| `--aviso` | `#8A5A00` | Alertas (cobro duplicado), pausa | 5,36:1 ✓ |

**Reglas duras del acento:**

- El botón primario es **mandarina con texto tinta** (6,0:1). **Nunca texto blanco sobre el acento**
  (3,12:1 ✗).
- El acento no se usa como color de texto de cuerpo; para eso está `--acento-700`.
- Un solo acento en toda la app. El azul de "enlace" no existe: los enlaces van subrayados en tinta.

### 3.2 Tema oscuro (P1, pero definido desde el día uno)

| Token | Valor | Contraste |
|---|---|---|
| `--fondo` | `#16130F` | — |
| `--superficie` | `#211C16` | — |
| `--texto` | `#F4EEE3` | 16,03:1 ✓ |
| `--texto-2` | `#B9AE9C` | 8,46:1 ✓ |
| `--linea` | `#3A332A` | — |
| `--acento` | `#FF6A33` | 6,49:1 ✓ |
| `--positivo` | `#56D6A0` | 10,16:1 ✓ |
| `--negativo` | `#FF9A85` | 9,0:1 ✓ |
| `--aviso` | `#E8C27A` | 10,96:1 ✓ |

Se activa con `prefers-color-scheme` y con un switch manual persistido en `localStorage`
(`mandale-tema`, valores `auto|claro|oscuro`). No es obligatorio para la demo; sí lo es que los
tokens existan para no reescribir CSS después.

### 3.3 Semántica de color (lo que nunca se rompe)

| Significado | Tratamiento |
|---|---|
| Dinero que **entra** | `+` y `--positivo`, sin fondo |
| Dinero que **sale** | `−` y tinta (no rojo: salir no es un error) |
| Comisión | tinta-600, más pequeño, con etiqueta "comisión" |
| Riesgo alto / pausa | **No rojo.** Tinta + franja `--aviso` + tiempo y opciones |
| Error del sistema | `--negativo` + icono + acción "Reintentar" |
| Éxito | `--positivo` + punto del hilo, nunca confeti |

---

## 4. Tipografía

### 4.1 Familias

| Rol | Familia | Por qué |
|---|---|---|
| **Display / cifras héroe** | **Fraunces** (variable, 300–700, `opsz`) self-hosted, subset `latin` + `latin-ext`, 1 archivo `woff2` (~38 KB) | Serif cálida, con carácter latinoamericano y aire editorial. Hace que un saldo se lea como un titular, no como un reporte. Es la diferencia entre Mándale y cualquier dashboard. |
| **UI / cuerpo** | System stack: `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif` | 0 KB, se siente nativa en cada teléfono, y es la opción correcta para el chrome de un PWA. |
| **Cifras en tablas y listas** | System stack con `font-variant-numeric: tabular-nums` | Alineación perfecta en columnas de montos. |

> El contraste serif/sans es intencional y está acotado: **la serif solo aparece en montos héroe y
> títulos de pantalla**. Nunca en tablas, formularios, botones ni navegación. Una sola familia por
> rol, sin excepciones.

### 4.2 Escala (base 16)

| Token | Tamaño / línea | Peso | Uso |
|---|---|---|---|
| `--t-display` | 40 / 44 | 600 | Saldo total en el home |
| `--t-h1` | 32 / 36 | 600 | Monto en el flujo de envío, título de éxito |
| `--t-h2` | 24 / 30 | 600 | Título de pantalla |
| `--t-h3` | 20 / 26 | 600 | Título de sección |
| `--t-body` | 16 / 24 | 400 | Texto, inputs, botones |
| `--t-body-s` | 14 / 20 | 400 | Filas secundarias, ayudas |
| `--t-label` | 12 / 16 | 600, `letter-spacing: .06em`, `uppercase` | Etiquetas de campo y de sección |
| `--t-num` | 15 / 20 | 500, tabular | Montos en listas |

Reglas: una sola talla display por pantalla; nada de texto menor a 12 px; `text-wrap: balance` en
títulos; el texto de las cifras es seleccionable (`user-select: text`) para que se pueda copiar.

### 4.3 Formato de dinero (no negociable)

```
USD 1.941,50        ← código + número, espacio duro
$ 1.629.400         ← moneda local con su símbolo nacional
−USD 200,50 + USD 0,50 comisión
```

- `Intl.NumberFormat(locale, { style: 'currency', currency, minimumFractionDigits, maximumFractionDigits })`
  con locale por país de residencia (`es-AR`, `es-BO`, `es-PE`, `es-CO`).
- Decimales: los de `moneda.decimales` (2 para USD/ARS, 6 para USDT).
- **Cero aritmética en el cliente**: se muestran los números que manda el backend
  (`contratos_api.md` §1). Si hay que sumar algo, se suma en el servidor.
- Para lectores de pantalla: `aria-label` con el monto en palabras ("mil novecientos cuarenta y un
  dólares con cincuenta").

---

## 5. Espaciado, radios y elevación

| Token | Valor | Uso |
|---|---|---|
| `--e-1` | 4 px | Separación icono-texto |
| `--e-2` | 8 px | Gap dentro de chips, paddings compactos |
| `--e-3` | 12 px | Gap entre filas |
| `--e-4` | 16 px | Padding de tarjeta compacta |
| `--e-5` | 20 px | **Gutter de página** y padding de tarjeta |
| `--e-6` | 24 px | Gap entre secciones |
| `--e-8` | 32 px | Separación de bloques mayores |
| `--e-10` | 40 px | Aire antes del CTA fijo |
| `--e-16` | 64 px | Alto de la tab bar + safe area |

**Radios (regla única, sin excepciones):** acciones = **pill** (999 px) · tarjetas y sheets = **20 px**
(sheets 28 px arriba) · inputs = **14 px** · chips = **999 px** · avatares = **999 px**.

**Elevación:** las tarjetas **no llevan sombra**; llevan borde de 1 px `--linea`. Solo hay dos
elevaciones en toda la app: sheet (`0 -8px 40px rgb(20 18 14 / .14)`) y tab bar cuando hay scroll
debajo (`0 -1px 0 --linea`). Una sola lógica, siempre.

**Layout:** contenedor `max-width: 480px` centrado en móvil; en ≥1024 px, dos columnas
(navegación lateral 240 px + contenido 480 px) sin cambiar componentes. Safe areas con
`env(safe-area-inset-*)`.

---

## 6. Iconografía

- **Lucide**, trazo 1,75 px, 24×24 (20 px en filas), `stroke: currentColor`.
- Se instala como sprite SVG propio en `src/iconos/` (20 iconos inline, ~4 KB) en vez de la
  dependencia completa. Cero emojis en el chrome.
- Set mínimo: `inicio`, `enviar`, `actividad`, `radar`, `usuario`, `mas`, `menos`, `flecha-izq`,
  `flecha-der`, `chevron`, `reloj`, `escudo`, `alerta`, `check`, `equis`, `candado`, `ojo`,
  `ojo-tachado`, `telegram`, `copiar`, `compartir`.
- El ícono activo de la tab bar se rellena (`fill`), el inactivo es de trazo. Es el patrón nativo de
  iOS/Android y elimina la necesidad de un indicador extra.

---

## 7. Componentes (16, todos con estados)

| Componente | Especificación |
|---|---|
| **AppHeader** | 56 px, título `--t-h2`, back de 44 px, acción a la derecha. Fondo papel; al hacer scroll aparece línea inferior de 1 px. Nunca título centrado. |
| **TabBar** | 64 px + safe area, 4 tabs (Inicio · Enviar · Actividad · Radar). Activo: ícono relleno + label 600 + hilo de 16×2 px debajo. Inactivo: trazo + `--tinta-600`. |
| **Money** | `<Money valor moneda signo />`: código de moneda en `--t-label` si es ambiguo, número tabular, signo y color según §3.3, `compacto` para listas. |
| **BalanceHero** | Tarjeta sin sombra, radio 20: saldo total en `--t-display` (Fraunces), "≈ USD 3.105,36" en `--t-body-s`, cuentas como filas con su moneda, hilo decorativo de 1,5 px entre ellas, tasa vigente al pie en `--t-label`. Altura reservada (anti-CLS). |
| **Button** | Primario (mandarina + tinta, pill, 52 px, peso 600); secundario (borde 1,5 px tinta, transparente); ghost (texto tinta, 44 px); destructivo (texto `--negativo`). Press: `scale(.97)` 120 ms. Deshabilitado: 40% opacidad, sin cambio de color. Loading: el hilo avanza dentro del botón, el texto no cambia. |
| **Card** | Superficie, borde `--linea`, radio 20, padding 20, gap 12. Título opcional `--t-h3` + acción "Ver todo" en `--t-body-s`. |
| **ListRow** | 64 px mínimo, icono/avatar 40 px, título `--t-body` 500, subtítulo `--t-body-s` `--tinta-600`, monto a la derecha tabular, chevron opcional. Separador de 1 px sangrado 56 px. Press: fondo `--linea` al 40%, sin escala. |
| **Chip** | 36 px, pill, borde 1 px; activo: fondo tinta, texto papel. Fila con scroll horizontal y `scroll-snap`. |
| **Field** | Label `--t-label` arriba (nunca placeholder como label), input 52 px radio 14, borde `--linea`, foco con anillo de 2 px `--acento` + borde tinta. Error: borde `--negativo` + mensaje 14 px + `aria-describedby`. Ayuda a la derecha del label (ej. "Saldo: USD 120,40"). |
| **MoneyInput** | Monto grande centrado (32 px) editable con `inputmode="decimal"`, selector de moneda a la izquierda, segmented control **Envía / Recibe** arriba. El símbolo no se escribe: se muestra. |
| **Sheet** | Bottom sheet radio 28 arriba, handle de 36×4, detents 50%/90%, arrastre para cerrar, `Esc` y click en backdrop. Foco atrapado. |
| **RiskPanel** | Nivel como etiqueta de texto (no semáforo de color), señales en lista con marca del hilo a la izquierda, y **las opciones vienen del backend** (`riesgo.opciones`) como botones. La opción recomendada va primera y con el estilo primario. |
| **Countdown** | Dígitos tabulares 32 px, "Disponible a las 14:32" debajo, hilo que se acorta como barra de tiempo. Sin animación de pulso. |
| **EmptyState** | Ilustración del hilo (SVG 120×80), título `--t-h3`, una línea de explicación y **una** acción. Nunca "No hay datos". |
| **Banner** | Inline, radio 14, fondo del color semántico al 8%, icono + texto + acción. Para cobro duplicado, sesión expirada, sin conexión. |
| **Skeleton** | Bloques con la forma exacta del contenido final, `--linea` al 60%, sin shimmer (respetar `prefers-reduced-motion`). |
| **Toast** | 1 por acción, abajo sobre la tab bar, 4 s, con acción "Deshacer" cuando aplica. |

---

## 8. Movimiento

| Interacción | Especificación |
|---|---|
| Press | `scale(.97)`, 120 ms, `cubic-bezier(.2,.8,.2,1)` — en press-in, no en release |
| Cambio de tab | Cross-fade 120 ms. **Nunca slide** (las tabs son pares, no profundidad) |
| Push / pop de pantalla | 240 ms `cubic-bezier(.23,1,.32,1)` / 200 ms al volver |
| Sheet | 280 ms `cubic-bezier(.32,.72,0,1)`, arrastre con spring |
| Aparición de señales de riesgo | 40 ms de stagger, solo la primera vez |
| Éxito del envío | El hilo se completa: `stroke-dashoffset` 700 ms, una sola vez |
| Pausa | El hilo se anuda: 300 ms, y queda quieto |
| Countdown | Sin animación. Solo cambian los dígitos |
| `prefers-reduced-motion` | Todo se colapsa a fade de 120 ms; el hilo aparece completo |

Prohibido: parallax, blur animado, bordes que brillan, loaders giratorios en el flujo principal,
animar el alto de un header, confeti.

---

## 9. Voz y copy

- **Español neutro latinoamericano, segunda persona (`tú`)**, frases cortas, sin jerga financiera.
- "Plata" se usa en el relato de marca (afuera); **en la UI se dice "dinero"**, "envío",
  "movimiento", "comisión", "destinatario".
- Prohibido: "transacción", "operación exitosa", "error inesperado", "lo sentimos", "por favor
  intente más tarde", "usuario".
- Los mensajes de error del backend ya vienen en español y se pueden mostrar
  (`contratos_api.md` §3). La UI **no reescribe** ese mensaje: agrega la acción ("Reintentar",
  "Revisar el monto").
- Títulos de acción en verbo + objeto: "Enviar dinero", "Agregar destinatario", "Analizar mensaje".
- Un solo texto por intención en toda la app: **"Enviar"** siempre, nunca "Transferir", "Mandar" o
  "Pasar" en botones.

**Ejemplos de copy crítico (el tono se define acá):**

| Situación | ❌ Mal | ✅ Mándale |
|---|---|---|
| Riesgo alto | "Operación bloqueada por seguridad" | "Tu envío de USD 800 a Juan está en pausa. Te damos 15 minutos para pensarlo." |
| Pausa cumplida | "Ya puede confirmar" | "Pasaron los 15 minutos. Tú decides: confirmar o cancelar." |
| Cancelación | "Operación cancelada" | "Cancelaste el envío. Protegiste USD 800 y no se cobró comisión." |
| Estafa detectada | "Fraude detectado" | "Esto tiene 3 señales de estafa. Te explicamos cuáles." |
| Sin conexión | "Error de red" | "Estás sin conexión. Te mostramos tus últimos datos guardados." |
| Sesión vencida | "401 token_expirado" | "Tu sesión venció. Entra de nuevo para seguir." |
| Éxito | "Operación completada" | "Mamá recibe Bs 1.392 en minutos. Le avisamos por Telegram." |

---

## 10. Accesibilidad (reglas de implementación)

- Todo control ≥44×44 px; separación mínima de 8 px.
- Foco visible siempre: anillo de 2 px `--acento` con `outline-offset: 2px`. Nunca `outline: none`.
- Jerarquía de encabezados real (`h1` por pantalla), landmarks (`header`, `main`, `nav`).
- Montos y cambios de saldo en `aria-live="polite"`.
- Sheets y modales: `role="dialog"`, `aria-modal`, foco atrapado, `Esc` cierra, foco devuelto al
  disparador.
- Formularios: `label` asociado, `autocomplete` correcto (`email`, `current-password`, `name`,
  `tel`), `inputmode` numérico en montos, errores con `aria-describedby` + `aria-invalid`.
- Nunca transmitir información solo por color: el signo y la palabra acompañan al color.
- Texto al 200% sin romper el layout; targets que crecen, no que se superponen.
- Contraste: los valores de §3 están medidos; cualquier color nuevo entra solo con su ratio.

---

## 11. PWA: manifest y shell

Manifest completo (lo que hoy falta está marcado):

```json
{
  "id": "/?app=mandale",
  "name": "Mándale",
  "short_name": "Mándale",
  "description": "Manda dinero entre países de Latinoamérica, rápido y sin sustos.",
  "lang": "es",
  "dir": "ltr",
  "start_url": "/",
  "scope": "/",
  "display": "standalone",
  "display_override": ["standalone", "minimal-ui"],
  "orientation": "portrait",
  "background_color": "#F7F3EC",
  "theme_color": "#F7F3EC",
  "categories": ["finance"],
  "icons": [
    { "src": "/iconos/192.png", "sizes": "192x192", "type": "image/png" },
    { "src": "/iconos/512.png", "sizes": "512x512", "type": "image/png" },
    { "src": "/iconos/maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable" }
  ],
  "screenshots": [
    { "src": "/capturas/home.png", "sizes": "1170x2532", "type": "image/png", "form_factor": "narrow" }
  ],
  "shortcuts": [
    { "name": "Enviar dinero", "url": "/enviar?atajo=1" },
    { "name": "Analizar un mensaje", "url": "/radar?pegar=1" }
  ],
  "share_target": {
    "action": "/radar",
    "method": "GET",
    "params": { "title": "titulo", "text": "texto", "url": "url" }
  }
}
```

Notas de implementación:

- **Icono nuevo obligatorio**: el actual es un placeholder de 2 colores. El icono es el logo: la
  "M" cortada por el hilo, sobre mandarina con tinta, y una versión maskable con 20% de margen
  seguro. Se nota en la pantalla de inicio del teléfono, que es donde el jurado instala la app.
- `theme_color` = color de fondo de la app (`#F7F3EC`), no el acento: así la barra de estado se
  funde con la app.
- `share_target` es la puerta de entrada de **Radar** desde WhatsApp (ver `03-MAPA-DE-PANTALLAS.md`).
- Service worker: precache del shell + `navigateFallback: '/offline.html'`; **nunca** cachear
  `/api/*`. Los datos financieros no se guardan en caché HTTP; si se muestra algo guardado, va con
  el sello "Sin conexión · datos de las 14:32".
- `Cache-Control: public, max-age=31536000, immutable` para `/assets/*` en Caddy.

---

## 12. Tokens (copiar tal cual)

```css
/* src/styles/tokens.css */
:root {
  /* color — claro */
  --tinta-900: #14120E;
  --tinta-700: #2B2621;
  --tinta-600: #57514A;
  --tinta-400: #8A817A;
  --papel: #F7F3EC;
  --superficie: #FFFDF9;
  --linea: #E4DCCE;
  --acento: #FF5A1F;
  --acento-700: #C63A0C;
  --positivo: #0E6B4F;
  --negativo: #A72A1B;
  --aviso: #8A5A00;

  /* tipografía */
  --fuente-display: "Fraunces", Georgia, "Times New Roman", serif;
  --fuente-ui: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  --t-display: 2.5rem;  --l-display: 2.75rem;
  --t-h1: 2rem;         --l-h1: 2.25rem;
  --t-h2: 1.5rem;       --l-h2: 1.875rem;
  --t-h3: 1.25rem;      --l-h3: 1.625rem;
  --t-body: 1rem;       --l-body: 1.5rem;
  --t-body-s: .875rem;  --l-body-s: 1.25rem;
  --t-label: .75rem;    --l-label: 1rem;

  /* espacio */
  --e-1: 4px;  --e-2: 8px;  --e-3: 12px; --e-4: 16px;
  --e-5: 20px; --e-6: 24px; --e-8: 32px; --e-10: 40px; --e-16: 64px;

  /* forma */
  --r-accion: 999px;
  --r-tarjeta: 20px;
  --r-input: 14px;
  --r-sheet: 28px;

  /* movimiento */
  --m-press: 120ms cubic-bezier(.2,.8,.2,1);
  --m-entrada: 240ms cubic-bezier(.23,1,.32,1);
  --m-salida: 200ms cubic-bezier(.23,1,.32,1);
  --m-sheet: 280ms cubic-bezier(.32,.72,0,1);

  /* elevación */
  --sombra-sheet: 0 -8px 40px rgb(20 18 14 / .14);
}

@media (prefers-color-scheme: dark) {
  :root {
    --tinta-900: #F4EEE3;
    --tinta-700: #E8E0D2;
    --tinta-600: #B9AE9C;
    --tinta-400: #8C8272;
    --papel: #16130F;
    --superficie: #211C16;
    --linea: #3A332A;
    --acento: #FF6A33;
    --acento-700: #FF8A5C;
    --positivo: #56D6A0;
    --negativo: #FF9A85;
    --aviso: #E8C27A;
  }
}

@media (prefers-reduced-motion: reduce) {
  * { animation-duration: .12s !important; transition-duration: .12s !important; }
}
```

---

## 13. Secciones del home (el orden es la historia)

| # | Sección | Contenido | Fuente |
|---|---|---|---|
| 1 | Saludo | "Hola, Valeria" + avatar → perfil | `/api/me` |
| 2 | **Saldo** | Total USD en Fraunces, cuentas USD/ARS, tasa vigente, hilo entre cuentas | `/api/me/saldo` |
| 3 | **Envío en pausa** (si existe) | Banner con countdown y "Retomar" | `/api/envios/{id}` |
| 4 | Acciones | Enviar (primaria) · Analizar mensaje · Destinatarios | — |
| 5 | **Este mes** | Recibido / Enviado / Gastado en tres columnas + número de movimientos | `/api/me/resumen` |
| 6 | **A quién le mandaste** | Top 2-3 destinatarios con monto y cantidad de envíos | `/api/me/por-destinatario` |
| 7 | **Tu plata rindió** | "+21,95% desde marzo" con mini-serie de tasa | `/api/me/rendimiento` |
| 8 | Alertas | Cobro duplicado con acción "Ver movimientos" | `/api/me/alertas` |
| 9 | Últimos movimientos | 3 filas + "Ver todo" | `/api/me/movimientos` |
| 10 | Protección | "Radar: 0 estafas detectadas este mes" (si hay dato) o CTA educativo | `/api/ia/analizar-estafa` |

Regla: **una sección, un número protagonista**. Si dos secciones compiten por atención, la de
abajo baja de jerarquía (tipografía y borde), no desaparece.
