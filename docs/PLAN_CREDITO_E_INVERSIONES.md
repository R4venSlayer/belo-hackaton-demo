# Mándale: crédito e inversiones para personas sin historial

> Plan de implementación sobre lo que ya existe (modelo de datos v2, libro mayor, motor de riesgo, asistente, PWA y bot).
> Estado: implementadas C0 (modelo y semilla), C1 (motor de crédito, `backend/apps/credito`), C2 (motor de inversiones, `backend/apps/inversiones`) C3 (pantallas de la PWA), C4 (IA, bot y riesgo: R12 en `reglas-v2`) y C5 (cierre diario, servicio `scheduler` y reloj de la demo).
> Todo es simulado: no hay dinero real, ni datos reales de personas, ni valores negociables reales.

---

## 1. Qué pide el reto y cómo encaja

El enunciado lo propone como idea de arranque: *"Finanzas para quien no tiene banco: ayudar a alguien sin historial bancario a ahorrar, pedir un crédito o invertir"*. Hay tres límites que aplican directo:

| Límite del reto | Cómo lo respeta el plan |
|---|---|
| Datos simulados, nada real | Personas, perfiles, créditos y fondos son sintéticos. Los fondos usan **nombres propios** (nunca los de una gestora real). Solo su rendimiento se ancla a datos públicos de la categoría (§6.3). |
| No evadir controles regulatorios | Se refuerzan los controles: perfil verificado por un asesor (KYC), capacidad de pago, divulgación de TNA, TEA y CFT antes de aceptar, consentimiento explícito, derecho de arrepentimiento, precancelación, tope de tasa por país y test del inversor (idoneidad). |
| Sin agentes que operen solos con la plata | La IA explica, simula y prepara borradores. **Nunca** solicita, acepta, paga, suscribe ni rescata. Cada operación la confirma la persona, igual que los envíos (§9.4 del contrato). |

## 2. Verificación de las funcionalidades propuestas

| Propuesta | Veredicto | Ajuste recomendado |
|---|---|---|
| Usuarios ya creados con un perfil de riesgo verificado por un asesor | ✅ Viable y realista (es el KYC y la verificación de ingresos de una entidad). | El perfil del asesor es el **punto de partida**. La diferencia frente a un banco está en sumarle el **historial alternativo** que la app ya tiene: ingresos recibidos, remesas regulares, ahorro y pagos de cuotas. Así la persona construye historial dentro de Mándale. |
| Prestar más o menos según el perfil | ✅ Es tarificación por riesgo (*risk-based pricing*), lo normal en una entidad financiera. | El límite sale del **mínimo** entre el tope de la categoría, la **capacidad de pago** (cuota ≤ 30 % del ingreso neto de otras deudas) y un **escalón** para el primer crédito. Sin capacidad de pago no es un crédito responsable. |
| Perfilamiento por riesgo | ⚠️ Con un cuidado. | **No usar el segmento `migrante` ni la nacionalidad como variable**: sería discriminatorio. Solo se usan el comportamiento financiero y el perfil verificado. Cada decisión se explica con sus factores, porque una negativa tiene que poder justificarse. |
| Fondos de inversión vinculados | ✅ Viable. | Hacen falta un **test del inversor** (perfil conservador, moderado o agresivo), advertencias de riesgo y, como en un fondo real, cuotapartes, valor cuota diario, horario de corte y plazos de liquidación. |
| Transacciones y comisiones como en la realidad | ✅ Viable si las reglas son las reales y los valores se configuran. | Se simulan los **mecanismos reales**: sistema francés, IVA sobre intereses, seguro de saldo deudor, comisión de otorgamiento, punitorios, CFT, honorarios incluidos en el valor cuota, comisión de rescate anticipado, T+0/T+1/T+2 con feriados. Los **valores** son parámetros de referencia marcados como supuestos (§10). |
| Personas sin historial que no califican | ➕ Falta en la propuesta. | Un **crédito constructor de historial**, garantizado con el propio ahorro de la persona en el fondo de liquidez. Existe en el mercado (*credit builder*) y le da un camino a quien hoy recibiría un "no". |

## 3. Qué reutilizamos

| Ya existe | Uso en crédito e inversiones |
|---|---|
| `operacion` + `asiento` con triggers (`fn_aplicar_asiento`, inmutabilidad) e idempotencia | La pata de efectivo de desembolsos, pagos, suscripciones y rescates. |
| `fn_registrar_operacion` (D6) | Registrar cada operación y sus asientos en una transacción. |
| Motor de riesgo R1–R11 y `evaluacion_riesgo` | Evaluar la aceptación del crédito (dispositivo nuevo, cuenta tomada) y una regla nueva, R12 (§7.3). |
| Datos en vivo con caché y respaldo (CriptoYa, feriados de Nager.Date) | Liquidación T+n en días hábiles y la fuente de valores cuota (ArgentinaDatos). |
| Consultas de gestión (`resumen`, `rendimiento`, `movimientos`) | Indicadores de flujo de caja para el puntaje y la vista "Mi dinero". |
| `cuenta.tipo = 'ahorro'` (existe y no se usa) | La garantía del crédito constructor. |
| Asistente (§9.4) y bot de Telegram (avisos) | Explicar ofertas, simular, preparar borradores, recordatorios de cuotas y consultas de solo lectura. |
| Generador `ml/generar_datos.py` y pruebas de `db/tests` | Personas de demo con historial coherente y pruebas de integridad. |

## 4. Personas de la demo

Cada una con un perfil verificado por un asesor, cargado en la semilla. Valeria conserva sus cifras de §12 (no se le cargan créditos ni inversiones en la semilla: la demo los crea en vivo).

| Persona | Situación | Perfil del asesor | Resultado esperado |
|---|---|---|---|
| **Valeria** (freelancer, AR) | Cobra en USD de clientes del exterior, ingresos regulares, ahorra en dólares | B · moderado | Oferta de hasta ~US$ 2.000 a 12 meses. Puede invertir en los tres fondos. |
| **Jorge** (cuentapropista, AR, nuevo) | 4 meses en la app, ingresos irregulares, manda remesas cada mes | C · conservador | Primer crédito escalonado de 250.000 ARS (25 % del tope de C en pesos). Se le explica cómo subir el límite. |
| **Rosa** (familia, BO) | Recibe remesas, ahorra poco, sin ingresos verificables propios | D · conservador | Sin crédito tradicional. Se le ofrece el **crédito constructor** con su ahorro y el fondo de liquidez. |
| **Martín** (freelancer, CO) | Tiene un crédito vigente con una cuota vencida hace 8 días | C · moderado | Muestra la mora: punitorios, aviso por Telegram y que no puede pedir otro crédito. |

## 5. Crédito

### 5.1 Puntaje y categoría (determinista y explicable)

`puntaje (0–1000) = base del asesor + comportamiento en la app`, con factores que se guardan y se muestran.

| Factor | Fuente | Efecto |
|---|---|---|
| Categoría del asesor (A–E) e ingreso verificado | `perfil_financiero` | Base: A 700, B 600, C 500, D 400, E 250 |
| Ingresos regulares: meses con ingreso de los últimos 6 | `operacion` tipo `ingreso` | Hasta +80 |
| Estabilidad: coeficiente de variación del ingreso mensual | `operacion` | Hasta +40, o −40 si es muy volátil |
| Remesas regulares (constancia de pago a la familia) | `operacion` tipo `envio` | Hasta +40 |
| Ahorro: saldo promedio frente al gasto mensual | `asiento` y `cuenta` | Hasta +60 |
| Antigüedad en la app | `usuario.fecha_registro` | Hasta +30 |
| Historial de cuotas en Mándale | `cuota` | +20 por cuota a tiempo (máx. +150). Cada atraso de más de 5 días: −60 |
| Mora vigente, o cuenta tomada o bloqueada | `cuota`, `reporte_fraude` | Sin oferta |

**Nunca** entran el segmento, la nacionalidad, el país de origen, el género ni la edad. Haber sido víctima de una estafa no penaliza.

Categoría final: A ≥ 800 · B 650–799 · C 500–649 · D 350–499 · E < 350. El comportamiento puede bajar la categoría del asesor; para superarla hacen falta 3 cuotas pagadas a tiempo en Mándale, y como mucho un escalón (así el asesor sigue siendo el punto de partida).

### 5.2 Límite y capacidad de pago

```
ingreso considerado = mín(ingreso verificado por el asesor, ingreso observado en la app × 1,1)
cuota máxima       = 30 % × ingreso considerado − obligaciones mensuales declaradas
monto por capacidad = valor presente de la cuota máxima al plazo y a la tasa de la categoría
límite             = mín(tope de la categoría, monto por capacidad, escalón)
escalón            = solo para historial corto (categoría C o D, o menos de 6 meses en la app):
                     primer crédito: 25 % del tope; +25 % cada 3 cuotas pagadas a tiempo; un atraso lo reinicia
```

Ejemplo, Valeria:
- Datos: categoría B, ingreso verificado US$ 2.400, sin otras deudas, 13 meses en la app (sin escalón).
- Cuota máxima: 30 % × 2.400 = US$ 720.
- Monto por capacidad: valor presente de 720 a 12 meses al 32 % TNA ≈ US$ 7.300.
- Límite: mín(2.000, 7.300) = **US$ 2.000**.

Ejemplo, Jorge:
- Datos: categoría C, 4 meses en la app (con escalón).
- Ingresos en pesos: crédito en ARS con la tarifa C (tope 1.000.000 ARS).
- Límite: mín(1.000.000, capacidad, 25 % × 1.000.000) = **250.000 ARS**.

### 5.3 Tarifa por categoría (valores de referencia, configurables)

Créditos en **USD digitales** para quien tiene ingresos en USD verificados (ver la decisión 1 en §11).

| Categoría | TNA | Otorgamiento | Seguro de saldo deudor | Monto máx. | Plazo |
|---|---|---|---|---|---|
| A | 24 % | 1,5 % | 0,08 % mensual | US$ 3.000 | 3–18 meses |
| B | 32 % | 2,0 % | 0,08 % mensual | US$ 2.000 | 3–12 meses |
| C | 45 % | 2,5 % | 0,10 % mensual | US$ 800 | 3–9 meses |
| D | Solo crédito constructor: 12 % | 0 % | 0,08 % mensual | 90 % del ahorro garantizado | 3–6 meses |
| E | Sin oferta: se explica el motivo y el camino para mejorar | | | | |

Parámetros por **país de residencia** (tabla `parametro_pais_credito`):
- IVA sobre intereses: AR 21 %.
- Impuestos al desembolso: CO GMF 4 × 1000; PE ITF 0,005 %.
- Tope de tasa: la tasa de usura en CO.
- Días de arrepentimiento: AR 10 días corridos.
- Punitorio: 50 % de la tasa compensatoria, con tope legal.

Si la oferta supera el tope del país, no se ofrece.

### 5.4 Cálculos (como en una entidad real)

- **Sistema francés** (cuota fija): `i = TNA / 12`, `cuota = P · i / (1 − (1 + i)^−n)`. Cada cuota se desglosa en capital, interés, IVA sobre el interés y seguro.
- **TEA** = `(1 + i)^12 − 1`.
- **CFT / CFTEA**: TIR de los flujos reales. El desembolso neto (monto − otorgamiento − impuestos) se compara con las cuotas totales (con IVA y seguro). Se calcula con bisección en `Decimal` y se muestra **antes** de aceptar, junto al total a pagar.
- **Desembolso**: entra el monto neto a la cuenta USD. El cronograma queda fijo desde ese momento.
- **Pago de cuota**: se imputa primero a punitorios, luego a intereses e IVA, luego al seguro y al final al capital.
- **Precancelación** total o parcial, **sin penalidad**: se recalculan las cuotas o se acorta el plazo.
- **Mora**:
  - El punitorio se devenga por día sobre el capital vencido.
  - Tramos: 1–30, 31–60, 61–90 y más de 90 días (incumplimiento).
  - Con la mora vigente se bloquean nuevos créditos.
- **Arrepentimiento**: dentro del plazo del país, se devuelve el capital y el crédito se cierra sin intereses ni comisiones.

### 5.5 Flujo de la persona

1. **Crédito → "¿Cuánto me prestan?"** La persona ve su categoría, su límite y **por qué** (los factores), además de cómo subirlo.
2. **Simulador**: ajusta el monto y el plazo, y ve cuota, TNA, TEA, CFT, total a pagar y cronograma. No se guarda nada.
3. **Solicitar**: se crea una **oferta firme** que vale 48 horas, con su evaluación de riesgo (fraude).
4. **Aceptar**: muestra los términos completos y el consentimiento explícito, con idempotencia. Si el dispositivo es nuevo o hay señal de cuenta tomada, aplica la fricción del motor de riesgo existente.
5. **Desembolso** a la cuenta USD y cronograma visible.
6. **Pagar**: cuota, adelanto o total. Se puede activar el débito automático en la fecha de vencimiento: lo autoriza la persona, es una regla fija y lo puede apagar cuando quiera. No es un agente.

## 6. Inversiones

### 6.1 Fondos (simulados, con nombres propios)

| Fondo | Tipo | Riesgo | Perfil mínimo | Honorarios anuales | Suscripción | Rescate | Liquidación | Mínimo |
|---|---|---|---|---|---|---|---|---|
| **Mándale Liquidez USD** | Mercado de dinero en dólares | 1 | Conservador | 1,0 % | 0 % | 0 % | T+0 si se pide antes de las 15:00 de Buenos Aires | US$ 1 |
| **Mándale Renta Fija Dólar** | Renta fija en USD | 3 | Moderado | 1,5 % | 0 % | 0,5 % si se rescata en menos de 30 días | T+1 hábil | US$ 10 |
| **Mándale Acciones Argentina** | Renta variable | 5 | Agresivo | 3,0 % | 0 % | 1,0 % si se rescata en menos de 90 días | T+2 hábiles | US$ 20 |

La persona puede invertir por encima de su perfil solo si acepta una advertencia explícita, como exigen los reguladores. El asistente no recomienda fondos fuera del perfil.

### 6.2 Mecánica real que se simula

- **Cuotapartes y valor cuota (NAV)**: se publica uno por día hábil, al cierre. Los honorarios se devengan a diario y **ya vienen descontados** del valor cuota, como en un fondo real.
- **Horario de corte**:
  - Antes del corte, la orden se concierta ese día.
  - Después del corte o en un feriado, se concierta el siguiente día hábil (se reutiliza Nager.Date).
  - La persona **no conoce el precio** al pedir: la orden queda `pendiente` hasta que se publica el valor cuota.
- **Suscripción**: el efectivo sale de la cuenta USD al pedir (contrato §14). Las cuotapartes se asignan con el valor cuota del día de concertación y pasan a la posición al liquidar.
- **Rescate**: se calculan las cuotapartes al valor del día y se descuenta la comisión de rescate si corresponde. El efectivo entra en T+n hábiles: queda "por liquidar" y no está disponible hasta ese día.
- **Valorización y ganancia**: `cuotapartes × valor cuota` frente al costo promedio ponderado, con rendimiento neto de honorarios.
- **Impuestos sobre la ganancia**: un parámetro por país, en 0 % para el MVP y marcado "a validar con un asesor tributario".

### 6.3 De dónde sale el rendimiento

Se usa un dato real, con respaldo, igual que las tasas de cambio:

- **Fuente**: ArgentinaDatos (`api.argentinadatos.com/v1/finanzas/fci/{mercadoDinero|rentaFija|rentaVariable}/{aaaa/mm/dd}`). Publica a diario el valor cuota (`vcp`) de todos los fondos argentinos por categoría.
- **Cálculo**: cada fondo simulado sigue la **mediana de la variación diaria** de los fondos de su categoría. En Liquidez y Renta Fija se toman los fondos en dólares, filtrados por nombre. Esa variación ya trae descontados los honorarios típicos de la categoría; se ajusta por la diferencia con los nuestros.
- **Respaldo**: sin red o sin datos para un día, un modelo determinista con semilla por fecha:
  - Liquidez: tasa anual fija.
  - Renta fija: tasa anual con ruido bajo.
  - Acciones: movimiento browniano geométrico con μ = 8 % y σ = 20 %.
- **Serie histórica**: se precarga un año de valores cuota en la semilla, así los gráficos y los rendimientos de 30 días y 1 año existen desde el primer momento.
- **Comparación en la app**: "¿qué habría pasado en plazo fijo?", con la tasa real de `.../tasas/plazoFijo` (en pesos y como referencia).

## 7. Modelo de datos (scripts `db/sql/055_credito.sql`, `057_inversiones.sql` y `085_datos_credito_inversion.sql`)

### 7.1 Cambios a lo existente

- **`ck_operacion_tipo`**: suma `desembolso`, `pago_credito`, `suscripcion` y `rescate`.
- **Categorías nuevas**: `credito` (intereses y seguro como costo) e `inversiones`.
- **Deuda y posiciones**: **no** son cuentas con saldo, por `ck_cuenta_saldo ≥ 0` y porque `/me/saldo` suma todas las cuentas. El libro mayor registra **solo la pata de efectivo** en la cuenta USD. La deuda y las posiciones viven en sus propias tablas, con invariantes verificables, en línea con la nota "Futuro: doble partida con cuentas del sistema" de §3.3.
- **`v_movimiento` y resúmenes**:
  - El desembolso no cuenta como "recibido".
  - La cuota pagada cuenta como gasto de categoría `credito`, solo por intereses, IVA y seguro (el capital es devolución).
  - Suscripciones y rescates se tratan como movimientos entre cuentas propias, sin gasto.

### 7.2 Tablas nuevas

| Tabla | Columnas clave |
|---|---|
| `perfil_financiero` | usuario (PK), categoria_asesor A–E, ingreso_mensual_verificado_usd, fuente_ingreso, obligaciones_mensuales_usd, perfil_inversor, verificado_por, verificado_en, vigente_hasta |
| `parametro_pais_credito` | pais, iva_interes, impuesto_desembolso, tope_tea, dias_arrepentimiento, factor_punitorio |
| `tarifa_credito` | producto (`personal`, `constructor`), categoria, tna, otorgamiento, seguro_mensual, monto_max, plazo_min/max, vigente_desde |
| `evaluacion_credito` | id, usuario, puntaje, categoria, factores (JSONB), ingreso_considerado, cuota_maxima, limite, version_reglas, creada_en |
| `oferta_credito` | id, evaluacion, monto, plazo, tna, tea, cft, cuota, total_a_pagar, cronograma (JSONB), vence_en, estado (`ofrecida`, `aceptada`, `vencida`, `rechazada`) |
| `credito` | id, usuario, oferta, producto, monto, plazo, tna, tea, cft, cuota, saldo_capital, estado (`vigente`, `en_mora`, `cancelado`, `arrepentido`), operacion_desembolso, garantia_cuenta (constructor), debito_automatico, otorgado_en |
| `cuota` | credito, numero, vencimiento, capital, interes, iva, seguro, punitorio, pagado, estado (`pendiente`, `pagada`, `vencida`), pagada_en |
| `pago_credito` | operacion, credito, imputacion (JSONB: punitorio, interés, IVA, seguro, capital) |
| `fondo` | id, nombre, tipo, riesgo 1–5, perfil_minimo, honorarios_anual, comision_suscripcion, comision_rescate, dias_rescate_penalizado, dias_liquidacion, hora_corte, zona_horaria, minimo_usd, categoria_referencia |
| `valor_cuota` | fondo, fecha, valor, fuente (`argentinadatos`, `modelo`). Único por (fondo, fecha) |
| `orden_fondo` | id, operacion, usuario, fondo, tipo (`suscripcion`, `rescate`), monto_usd, cuotapartes, valor_cuota, comision_usd, fecha_concertacion, fecha_liquidacion, estado (`pendiente`, `concertada`, `liquidada`, `cancelada`) |
| `posicion_fondo` | usuario, fondo, cuotapartes, costo_promedio. Caché, como `cuenta.saldo` |

**Invariantes** (pruebas en `db/tests`):
- `credito.saldo_capital = monto − Σ capital pagado`.
- `posicion_fondo.cuotapartes = Σ cuotapartes de órdenes liquidadas`.
- Un rescate no puede superar la posición.
- Cada orden y cada pago tiene su operación y su asiento en la cuenta USD.

## 8. API (secciones nuevas del contrato: §13 Crédito y §14 Inversiones)

| Método y ruta | Qué hace |
|---|---|
| `GET /api/credito/perfil` | Categoría, límite, factores explicados y cómo mejorar |
| `POST /api/credito/simular` | `{monto, plazo}` → cuota, tasas, CFT, total y cronograma. No guarda |
| `POST /api/credito/ofertas` | Oferta firme (48 horas) con su evaluación de riesgo |
| `POST /api/credito/ofertas/{id}/aceptar` | `{clave_idempotencia, acepta_terminos: true}` → desembolso |
| `GET /api/creditos` y `GET /api/creditos/{id}` | Créditos, cronograma y estado de mora |
| `POST /api/creditos/{id}/pagar` | `{tipo: cuota | adelanto | total, monto?, clave_idempotencia}` |
| `POST /api/creditos/{id}/arrepentimiento` | Dentro del plazo del país |
| `PATCH /api/creditos/{id}` | `{debito_automatico}` |
| `GET /api/fondos` y `GET /api/fondos/{id}/serie` | Catálogo, valor cuota, rendimientos de 30 días y 1 año, costos y perfil |
| `POST /api/inversiones/simular` | Comisiones, fecha de concertación y de liquidación, y cuotapartes estimadas |
| `POST /api/inversiones/ordenes` | `{fondo_id, tipo, monto_usd | cuotapartes | total, acepta_riesgo?, clave_idempotencia}` |
| `GET /api/me/inversiones` | Posiciones, valorización, ganancia y órdenes pendientes |

Errores nuevos, con el formato de §3:
- Cálculo de la oferta: `sin_capacidad_pago`, `supera_limite`, `tope_tasa_pais`.
- Estado del crédito y de la oferta: `mora_vigente`, `oferta_vencida`, `fuera_de_plazo`.
- Inversiones: `perfil_no_compatible`, `bajo_minimo`, `posicion_insuficiente`.

Permisos: todas las operaciones son **solo de la PWA**. El bot recibe solo lectura: próxima cuota y posiciones.

## 9. Procesos, IA, bot y PWA

**Cierre diario** (`python manage.py cerrar_dia [--fecha AAAA-MM-DD]`, servicio `scheduler` en compose):
1. Publica el valor cuota del día.
2. Concierta y liquida órdenes T+n.
3. Marca cuotas vencidas y devenga punitorios.
4. Ejecuta los débitos automáticos autorizados.
5. Vence ofertas.
6. Manda avisos por Telegram: "tu cuota vence mañana" y "tu rescate ya está disponible".

`--fecha` hace de **reloj de la demo**: es un script del equipo, no un endpoint, en línea con D2.

**Asistente (§9.4)**, con las mismas salvaguardas: la IA elige herramientas y redacta, las cifras salen del backend y la persona confirma.
- Herramientas nuevas:
  - `credito_perfil`: "¿cuánto me prestan y por qué?". La IA redacta los factores que devuelve el backend.
  - `simular_credito`: "si pido 500 a 6 meses…".
  - `mis_creditos`, `fondos`, `mis_inversiones`.
- Acciones nuevas: borrador de crédito y borrador de inversión, que se revisan y confirman en su pantalla.
- Pantallas nuevas: `credito` e `inversiones`.
- Educación: qué es un fondo, la CFT, por qué no conviene invertir dinero que se va a necesitar pronto.
- Nunca recomienda un fondo fuera del perfil ni dice que un rendimiento está garantizado.

**Regla de riesgo R12**: un envío a un **destinatario nuevo** dentro de las 24 horas siguientes a un desembolso suma 25 puntos. Es el patrón clásico de cuenta tomada (pedir un crédito y sacar la plata) y conecta el producto con "Seguridad sin fricción".

**Bot**: recordatorios de vencimiento y consultas de "próxima cuota" y "cómo van mis inversiones". Solo lectura.

**PWA**:
- Dos pestañas nuevas:
  - **Crédito**: perfil con factores, simulador con deslizador, oferta con CFT y cronograma, aceptar, mis créditos, pagar y adelantar.
  - **Inversiones**: catálogo con riesgo, rendimiento real y costos; test del inversor; detalle con gráfico del valor cuota; suscribir y rescatar con la simulación de comisiones y la fecha de liquidación; posiciones.
- En "Mi dinero": deuda total y valorización de inversiones.

## 10. Supuestos que hay que validar

Las tarifas y los parámetros de §5.3 y §6.1 son **valores de referencia para la simulación**, inspirados en prácticas de mercado, no cotizaciones vigentes. Fuentes para actualizarlos:
- Tasas de usura: Superfinanciera de Colombia.
- Tasas de referencia: BCRA y ArgentinaDatos (plazo fijo).
- Costos de fondos: los reglamentos de gestión publicados por la CAFCI.

Antes de un piloto real hacen falta un asesor legal y uno tributario por país.

## 11. Decisiones abiertas

1. **Moneda del crédito**:
   - Recomendado: USD digitales solo para quien tiene ingresos verificados en USD, y moneda local para el resto. Así se evita el descalce cambiario y se respetan restricciones como las de prestar en dólares a quien cobra en pesos.
   - Alternativa para el MVP: solo USD, porque las personas de la demo cobran en USD o reciben remesas en USD.
2. **Países del MVP**: AR y CO alcanzan para mostrar diferencias (IVA, GMF, usura).
3. **Fondos anclados a datos reales** (recomendado) o 100 % sintéticos.
4. **Frontend**: seguir con la PWA en React (recomendado por tiempo) o migrar a Angular, como dice `docs/FASES.md`.
5. **Reloj de la demo**: comando del equipo (recomendado, coherente con D2) o endpoint de demo.

## 12. Fases de implementación

Cada fase es una rama y un PR, con pruebas.

| Fase | Entrega | Pruebas | Esfuerzo |
|---|---|---|---|
| **C0. Modelo y semilla** | Scripts 100 y 110; datos de referencia (tarifas, parámetros por país, fondos); 4 personas en `generar_datos.py`; un año de valores cuota; contrato §13–§14 | `db/tests`: esquema, invariantes, semilla de cada persona (tabla como la de §12), permisos | 1 día |
| **C1. Motor de crédito** | Puntaje, límite, tarifa, sistema francés, CFT, simular, oferta, aceptar con desembolso, pagar, precancelar, arrepentimiento | Unitarias con casos calculados a mano (cuota, TEA, CFT, imputación); flujos HTTP; idempotencia; Valeria, Jorge, Rosa y Martín dan lo esperado | 1,5 días |
| **C2. Motor de inversiones** | Valor cuota (ArgentinaDatos con respaldo), órdenes con horario de corte y T+n con feriados, comisiones, posiciones | Corte antes y después de hora, feriado, rescate anticipado con comisión, rescate mayor que la posición, sin red | 1 día |
| **C3. PWA** | Pantallas de Crédito e Inversiones y tarjetas en Inicio y "Mi dinero" | Prueba en navegador de cada flujo | 1,5 días |
| **C4. IA, bot y riesgo** | Herramientas y acciones del asistente, R12, avisos y consultas del bot | Pruebas del asistente con Gemini simulado: no inventa cifras, no opera solo | 1 día |
| **C5. Cierre diario y demo** | `cerrar_dia`, servicio `scheduler`, guion de demo con el reloj | Mora, débito automático y liquidación al avanzar días | 0,5 días |

**Recorte para la demo** (si el tiempo aprieta): C0, C1 sin arrepentimiento ni débito automático, C2 solo con Liquidez y Renta Fija, C3 y las herramientas de consulta de C4. La mora se muestra con la persona sembrada (Martín), sin el cierre diario.

## 13. Guion de la demo (3 minutos)

1. **Valeria** pregunta al asistente "¿cuánto me pueden prestar?". El asistente le muestra el límite de US$ 2.000 y los factores: ingresos regulares, ahorro y antigüedad.
2. En el simulador elige US$ 800 a 6 meses y ve la cuota, la TEA y el CFT. Acepta y recibe el desembolso.
3. Intenta mandar esos US$ 800 a un contacto nuevo: R12 suma riesgo y aparece la pausa. Es la seguridad sin fricción conectada con el crédito.
4. **Jorge**, sin historial, recibe un primer crédito de 250.000 ARS y ve cómo subir de escalón.
5. **Rosa** no califica: se le ofrece ahorrar en Liquidez USD y el crédito constructor.
6. **Valeria** invierte US$ 300 en Renta Fija después del corte. La orden queda pendiente; el equipo avanza el reloj, se concierta al valor cuota del día y se ve la ganancia frente al plazo fijo.
7. **Martín** está en mora. El equipo avanza el reloj al vencimiento de la cuota siguiente: suben la mora y el punitorio. Si activó el débito automático y tiene saldo, el cierre paga primero la cuota vencida y después la nueva, y el crédito vuelve a estar al día.

**Comandos del equipo para el guion** (desde `infra/`; no son endpoints):

| Paso | Comando |
|---|---|
| Antes de empezar | `../db/herramientas/reiniciar_demo.sh` restaura la semilla y `./reloj_demo.sh real` deja el reloj real |
| Paso 6: después del corte | `./reloj_demo.sh 2026-11-30T16:00:00-03:00` (la orden queda para el día hábil siguiente) |
| Paso 6: el día siguiente, después del cierre | `./reloj_demo.sh 2026-12-01T19:00:00-03:00` (se publica el valor cuota y se concierta) |
| Paso 7 | `./reloj_demo.sh 2026-12-19T10:00:00-03:00` (venció la cuota 4 de Martín) |
| Al terminar | `./reloj_demo.sh real` y `../db/herramientas/reiniciar_demo.sh` |
