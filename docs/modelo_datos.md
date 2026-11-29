# Mándale: modelo de datos

> Propuesta de modelo lógico. Se implementa en **PostgreSQL 16** (esquema `mandale`)
> desde la hackatón, con scripts SQL (ver `db/PLAN.md`), y está pensado para crecer sin rediseñar.
> Responsable: IA y datos. Implementación en Django: backend.

---

## 1. Principios de diseño (por qué es escalable)

| Principio | Decisión | Por qué escala |
|---|---|---|
| **Identificadores** | UUID en todas las tablas principales | Se pueden generar en cualquier servicio sin chocar, no revelan volumen y facilitan unir bases o particionar |
| **Montos** | `DECIMAL(20,6)`, nunca `float` | Sin errores de redondeo; 6 decimales cubren dólares digitales (USDT/USDC usan 6) |
| **Monedas y países** | Tablas de referencia con códigos ISO (4217 y 3166-1) | Agregar un país o moneda es un registro, no un cambio de código |
| **Saldos** | **Libro mayor (asientos)** como verdad; saldo de la cuenta como caché | Auditoría completa, se puede reconstruir cualquier saldo y soporta varias monedas |
| **Operación vs. asiento** | La operación es el hecho de negocio; los asientos son su efecto contable | Un envío con recarga y conversión genera varios asientos sin duplicar la operación |
| **Riesgo separado** | `EVALUACION_RIESGO` en su propia tabla, con versión de reglas y modelo | Se puede reevaluar, auditar y comparar versiones sin tocar las operaciones |
| **Etiquetas de fraude separadas** | `REPORTE_FRAUDE` aparte, nunca columnas en la operación | En la realidad la etiqueta llega después; evita que el modelo "vea el futuro" |
| **Tiempo** | Todas las fechas en UTC con zona (`timestamptz`) | Usuarios en varios países sin ambigüedad |
| **Idempotencia** | `clave_idempotencia` única en operaciones | Un doble toque o reintento no duplica un envío |
| **Datos sensibles** | Identificadores de cuentas enmascarados o con hash | Menos riesgo si se filtra la base |
| **Estados como catálogos** | Valores cerrados (choices) documentados | Validación consistente en backend, bot y frontend |

---

## 2. Diagrama

```mermaid
erDiagram
    PAIS ||--o{ MONEDA : "usa"
    USUARIO }o--|| PAIS : "reside en"
    USUARIO ||--o{ CUENTA : "tiene"
    MONEDA ||--o{ CUENTA : "denomina"
    USUARIO ||--o{ DISPOSITIVO : "usa"
    USUARIO ||--o{ DESTINATARIO : "registra"
    USUARIO ||--o{ OPERACION : "realiza"
    OPERACION ||--o{ ASIENTO : "genera"
    CUENTA ||--o{ ASIENTO : "afecta"
    OPERACION }o--o| DESTINATARIO : "envía a"
    OPERACION }o--o| COMERCIO : "paga a"
    COMERCIO }o--|| CATEGORIA : "pertenece a"
    OPERACION }o--o| CATEGORIA : "clasifica"
    OPERACION }o--o| DISPOSITIVO : "desde"
    OPERACION ||--o{ EVALUACION_RIESGO : "se evalúa"
    OPERACION ||--o{ REPORTE_FRAUDE : "puede tener"
    TASA_CAMBIO }o--|| MONEDA : "cotiza"
    USUARIO ||--o| PREFERENCIA : "configura"
    USUARIO ||--o{ VINCULO_TELEGRAM : "vincula"
    USUARIO ||--o{ TOKEN_VINCULACION : "genera"
    USUARIO ||--o{ NOTIFICACION : "recibe"
```

---

## 3. Tablas

Convenciones: `id` UUID salvo que se indique; fechas en UTC; JSON se guarda como `JSONB`; **MVP** = se implementa en la hackatón; **Futuro** = queda diseñada para después.

**Fechas de auditoría** (`docs/DECISIONES.md` D7). `actualizado_en` lo pone un trigger en cada `UPDATE`.

| Grupo | Tablas | Columnas |
|---|---|---|
| Se editan | `usuario`, `cuenta`, `destinatario`, `operacion`, `preferencia` | `creado_en` y `actualizado_en` |
| Solo se insertan | `asiento`, `evaluacion_riesgo`, `reporte_fraude`, `notificacion`, `token_vinculacion` | `creado_en` |
| Catálogos y referencia | `pais`, `moneda`, `categoria`, `comercio`, `tasa_cambio` | Ninguna (la tasa usa `vigente_desde`) |
| Fechas propias | `dispositivo`, `vinculo_telegram` | Las de su propio dato (`primer_uso`/`ultimo_uso`, `vinculado_en`/`desvinculado_en`) |

En las tablas de abajo las columnas `creado_en` y `actualizado_en` se omiten cuando vienen de esta regla.

### 3.1 Referencia

**PAIS** (MVP)
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| codigo | CHAR(2) PK | No | ISO 3166-1 alfa-2 (`AR`, `BO`, `CO`…) |
| nombre | VARCHAR(80) | No | |
| moneda_local | VARCHAR(4) FK → MONEDA | No | `ARS`, `BOB`… |
| activo | BOOLEAN | No | País habilitado en la app |

**MONEDA** (MVP)
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| codigo | VARCHAR(4) PK | No | ISO 4217 (3 letras) o código interno de hasta 4 (`USD`, `ARS`, `USDT`) |
| nombre | VARCHAR(50) | No | |
| decimales | SMALLINT | No | Para mostrar (2 para ARS, 6 para USDT) |
| es_digital | BOOLEAN | No | Dólar digital / stablecoin |

**CATEGORIA** (MVP)
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| codigo | VARCHAR(30) PK | No | `envios`, `arriendo`, `servicios`, `compras`, `suscripciones`, `ingresos`, `conversiones`, `credito`, `inversiones` |
| nombre | VARCHAR(50) | No | Texto para mostrar |

**COMERCIO** (MVP)
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| nombre | VARCHAR(120) | No | |
| categoria | FK → CATEGORIA | No | Categoría por defecto de sus cobros |
| pais | FK → PAIS | Sí | |
| es_suscripcion | BOOLEAN | No | Para detectar cobros recurrentes y duplicados |

**TASA_CAMBIO** (MVP)
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | BIGINT PK | No | Autoincremental (serie de tiempo); **no viene en el CSV** |
| moneda | FK → MONEDA | No | |
| unidades_por_usd | DECIMAL(20,6) | No | Ej. 1400 ARS por USD |
| vigente_desde | TIMESTAMPTZ | No | |
| fuente | VARCHAR(30) | No | `simulada`, o el proveedor real |
| **Único** | (moneda, vigente_desde) | | |
| **Índice** | (moneda, vigente_desde DESC) | | Buscar la tasa vigente en una fecha |

**Tasa vigente** (`docs/DECISIONES.md` D1): la última registrada para cada moneda, sin compararla con la fecha actual (`v_tasa_vigente`). Con datos simulados, las cifras de la demo no cambian según el día. Con tasas reales (fuera del MVP) se filtraría por `vigente_desde <= now()`.

### 3.2 Usuarios y cuentas

**USUARIO** (MVP)
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| auth_user_id | INTEGER UNIQUE FK → `public.auth_user(id)` | Sí | Usuario de Django con el que inicia sesión. NULL = sin acceso a la app (usuarios sintéticos). **No viene en el CSV**: lo asigna `cargar_semilla` |
| email | VARCHAR(254) UNIQUE | No | Correo de inicio de sesión, en minúsculas. En datos sintéticos, dominios reservados `.test` |
| nombre | VARCHAR(120) | No | |
| pais_residencia | FK → PAIS | No | |
| segmento | VARCHAR(20) | No | `migrante`, `freelancer`, `familia` |
| fecha_registro | TIMESTAMPTZ | No | |
| estado | VARCHAR(20) | No | `activo`, `bloqueado`, `cerrado` |

**CUENTA** (MVP): una por usuario y moneda (y tipo).
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| usuario | FK → USUARIO | No | |
| moneda | FK → MONEDA | No | |
| tipo | VARCHAR(20) | No | `principal`, `ahorro` |
| saldo | DECIMAL(20,6) | No | **Caché**: debe igualar la suma de sus asientos |
| version | INTEGER | No | Bloqueo optimista al actualizar el saldo |
| **Único** | (usuario, moneda, tipo) | | |

**DISPOSITIVO** (MVP)
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| usuario | FK → USUARIO | No | |
| huella_hash | CHAR(64) | No | SHA-256 del identificador del navegador; nunca el valor crudo |
| etiqueta | VARCHAR(60) | Sí | "Chrome en Android" |
| primer_uso | TIMESTAMPTZ | No | |
| ultimo_uso | TIMESTAMPTZ | No | |
| confiable | BOOLEAN | No | Pasa a `true` tras operaciones exitosas |
| **Único** | (usuario, huella_hash) | | |

**DESTINATARIO** (MVP)
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| usuario | FK → USUARIO | No | Dueño de la libreta |
| nombre | VARCHAR(120) | No | Como lo ve la persona ("Mamá") |
| pais | FK → PAIS | No | |
| moneda | FK → MONEDA | No | Moneda en la que recibe |
| relacion | VARCHAR(20) | Sí | `familia`, `amigo`, `trabajo`, `otro` |
| metodo | VARCHAR(20) | No | `billetera`, `cuenta_bancaria`, `qr` |
| identificador_enmascarado | VARCHAR(40) | No | `•••• 4821` (para mostrar) |
| identificador_hash | CHAR(64) | No | Para detectar la misma cuenta en varios usuarios (mulas) |
| fecha_alta | TIMESTAMPTZ | No | Clave para la regla R2 |
| estado | VARCHAR(20) | No | `activo`, `bloqueado`, `reportado` |
| **Índice** | (usuario, fecha_alta) | | |
| **Índice** | (identificador_hash) | | Cruzar entre usuarios (futuro) |

### 3.3 Operaciones y libro mayor

**OPERACION** (MVP): el hecho de negocio.
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| usuario | FK → USUARIO | No | |
| tipo | VARCHAR(20) | No | `ingreso`, `envio`, `gasto`, `recarga`, `conversion`, `desembolso`, `pago_credito`, `suscripcion`, `rescate` (los cuatro últimos: §3.8 y §3.9) |
| estado | VARCHAR(20) | No | `pendiente`, `pausada`, `completada`, `cancelada`, `fallida` |
| monto_origen | DECIMAL(20,6) | No | Siempre positivo |
| moneda_origen | FK → MONEDA | No | |
| monto_destino | DECIMAL(20,6) | Sí | Lo que llega (envíos y conversiones) |
| moneda_destino | FK → MONEDA | Sí | |
| monto_usd | DECIMAL(20,6) | No | Equivalente en USD al momento: base para reportes y riesgo |
| tasa_aplicada | DECIMAL(20,6) | Sí | Tasa usada (copia, no FK: la tasa histórica no cambia). **Convención: destino por unidad de origen.** Las conversiones de la semilla (anteriores al 29-11-2026) usan la inversa (pesos por dólar); ningún cálculo usa este campo |
| comision_usd | DECIMAL(20,6) | No | 0 si no aplica |
| ruta | VARCHAR(30) | Sí | `dolar_digital_qr`, `transferencia_bancaria` |
| destinatario | FK → DESTINATARIO | Sí | Solo envíos |
| comercio | FK → COMERCIO | Sí | Solo gastos |
| categoria | FK → CATEGORIA | Sí | Asignada por regla o por la persona |
| descripcion | VARCHAR(200) | Sí | "Pago de cliente · Canadá" |
| mensaje | VARCHAR(200) | Sí | Mensaje para el destinatario |
| dispositivo | FK → DISPOSITIVO | Sí | |
| operacion_padre | FK → OPERACION | Sí | Ej. la recarga que acompaña a un envío, o el envío parcial |
| disponible_desde | TIMESTAMPTZ | Sí | Fin de la pausa de seguridad |
| clave_idempotencia | VARCHAR(64) | No | Única por usuario |
| fecha | TIMESTAMPTZ | No | Momento de la operación |
| completada_en | TIMESTAMPTZ | Sí | |
| **Único** | (usuario, clave_idempotencia) | | |
| **Índice** | (usuario, fecha DESC) | | Movimientos y resúmenes |
| **Índice** | (usuario, tipo, fecha) | | Resumen del mes |
| **Índice** | (usuario, destinatario, fecha) | | Totales por destinatario, regla R8 |

**ASIENTO** (MVP): libro mayor. Cada operación genera uno o más asientos.
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | BIGINT PK | No | Autoincremental; **no viene en el CSV** |
| operacion | FK → OPERACION | No | |
| cuenta | FK → CUENTA | No | |
| monto | DECIMAL(20,6) | No | **Con signo**: positivo entra, negativo sale |
| saldo_resultante | DECIMAL(20,6) | No | Saldo de la cuenta después del asiento |
| creado_en | TIMESTAMPTZ | No | Momento del movimiento contable (orden cronológico) |
| **Único** | (operacion, cuenta) | | Una operación afecta cada cuenta una sola vez; sirve para cargas idempotentes |
| **Índice** | (cuenta, creado_en) | | |

Ejemplo: "Recargar 80,10 USD desde pesos y enviar 200,50 USD a Mamá" son 2 operaciones (conversión y envío, la primera como `operacion_padre`) y 3 asientos: −112.140 ARS, +80,10 USD, −200,50 USD.

> **Regla de integridad:** `CUENTA.saldo` = suma de sus `ASIENTO.monto`. Operación, asientos y actualización del saldo van en **una sola transacción de base de datos**.
> **Futuro:** contabilidad de doble partida completa con cuentas del sistema (comisiones, cuentas puente por país).

### 3.4 Riesgo y fraude

**EVALUACION_RIESGO** (MVP): una o varias por operación (por ejemplo, al reevaluar con el propósito). **Vale la más reciente** (`creado_en` mayor); las anteriores quedan como historial (`docs/DECISIONES.md` D5).
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| operacion | FK → OPERACION | No | |
| puntaje | SMALLINT | No | 0–100 |
| nivel | VARCHAR(10) | No | `bajo`, `medio`, `alto` |
| reglas_cumplidas | JSONB | No | `[{"regla": "R1", "puntos": 25}, …]` |
| senales_texto | JSONB | No | Frases mostradas a la persona |
| probabilidad_modelo | DECIMAL(5,4) | Sí | Salida de XGBoost (R11) |
| version_reglas | VARCHAR(20) | No | `reglas-v1` |
| version_modelo | VARCHAR(40) | Sí | Nombre o hash del `.joblib` |
| perfil_snapshot | JSONB | No | Promedio, umbral, conteos usados al evaluar (reproducibilidad) |
| senales_comportamiento | JSONB | No | `{"pego_cuenta": true, "cambios_pestana": 3}` |
| proposito | VARCHAR(30) | Sí | Respuesta de la pregunta del nivel medio |
| decision | VARCHAR(20) | Sí | `confirmo`, `cancelo`, `espero`, `envio_parcial` |
| creado_en | TIMESTAMPTZ | No | |
| **Índice** | (nivel, creado_en) | | Métricas |

**REPORTE_FRAUDE** (MVP): la etiqueta, separada de la operación.
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| operacion | FK → OPERACION | No | |
| origen | VARCHAR(20) | No | `sintetico` (datos generados), `usuario`, `analista` |
| tipo_estafa | VARCHAR(30) | Sí | `falso_familiar`, `falso_reclutador`, `inversion_falsa`, `cuenta_tomada`, `falso_vendedor`, `falso_soporte` |
| confirmado | BOOLEAN | No | |
| creado_en | TIMESTAMPTZ | No | |

> **El backend nunca lee esta tabla para decidir un envío.** Solo la usan el entrenamiento del modelo y las métricas.

### 3.5 Canales y preferencias

**PREFERENCIA** (MVP)
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| usuario | FK → USUARIO PK | No | 1 a 1 |
| ocultar_montos_telegram | BOOLEAN | No | |
| umbral_alerta_usd | DECIMAL(20,6) | Sí | Umbral que configura la persona |
| idioma | VARCHAR(5) | No | `es` |
| creado_en / actualizado_en | TIMESTAMPTZ | No | Fechas de auditoría (D7) |

**TOKEN_VINCULACION** (MVP)
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| usuario | FK → USUARIO | No | |
| token_hash | CHAR(64) | No | Se guarda el hash, nunca el token |
| expira_en | TIMESTAMPTZ | No | creado + 10 min |
| usado_en | TIMESTAMPTZ | Sí | Un solo uso |
| creado_en | TIMESTAMPTZ | No | |

**VINCULO_TELEGRAM** (MVP)
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| usuario | FK → USUARIO | No | |
| chat_id | BIGINT | No | Único entre vínculos activos |
| activo | BOOLEAN | No | |
| vinculado_en | TIMESTAMPTZ | No | |
| desvinculado_en | TIMESTAMPTZ | Sí | |
| **Único parcial** | (chat_id) WHERE activo | | Un chat activo pertenece a una sola persona |
| **Único parcial** | (usuario) WHERE activo | | Una persona tiene como máximo un chat activo (`docs/DECISIONES.md` D4); al vincular uno nuevo, el backend desactiva el anterior en la misma transacción |

**NOTIFICACION** (MVP: la usan los avisos del bot)
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| usuario | FK → USUARIO | No | |
| canal | VARCHAR(20) | No | `telegram`, `push`, `email` |
| tipo | VARCHAR(30) | No | `envio_entregado`, `cobro_duplicado`, `pausa_lista`, `cuota_por_vencer`, `rescate_disponible` (los dos últimos: fase C4; el `CHECK` se reemplaza en `057_inversiones.sql`) |
| payload | JSONB | No | |
| estado | VARCHAR(20) | No | `pendiente`, `enviada`, `fallida` |
| creado_en / enviada_en | TIMESTAMPTZ | | |

### 3.6 Futuro (no implementar en la hackatón)

| Tabla | Para qué |
|---|---|
| `RESUMEN_MENSUAL` | Totales precalculados por usuario y mes cuando las consultas en vivo se vuelvan lentas |
| `AUDITORIA` | Quién cambió qué y cuándo (requisito regulatorio) |
| `SESION` | Inicios de sesión, IP y dispositivo, para la regla de cuenta tomada |
| `LIMITE` | Topes diarios o mensuales por usuario, país o regulación |
| `PROVEEDOR_PAGO` | Rutas y comisiones reales por corredor |

---

## 3.7 Semántica de montos y asientos

| Tipo de operación | Montos en `OPERACION` | Asientos |
|---|---|---|
| `ingreso` (pago recibido) | `monto_origen` en la moneda recibida; `monto_usd` equivalente | `+monto_origen` en la cuenta de esa moneda |
| `recarga` (depósito de fondos desde fuera, p. ej. banco local) | `monto_origen` en moneda local | `+monto_origen` en la cuenta local |
| `conversion` (entre cuentas propias) | `monto_origen` + `moneda_origen` (sale), `monto_destino` + `moneda_destino` (entra), `tasa_aplicada` = unidades de destino por unidad de origen (la semilla, anterior al 29-11-2026, usa la inversa) | `−monto_origen` en la cuenta origen y `+monto_destino` en la cuenta destino |
| `envio` | `monto_origen` = lo enviado **sin** comisión; `comision_usd` aparte; `monto_destino` en la moneda del destinatario | `−(monto_origen + comision_usd)` en la cuenta USD |
| `gasto` (cobro con tarjeta) | `monto_origen` y `monto_usd` | `−monto_origen` en la cuenta de esa moneda |

- **"Enviaste" en los resúmenes** = suma de `monto_usd` de los envíos (sin comisión). Las comisiones se muestran aparte.
- **En la lista de movimientos** el envío se muestra como `−(monto_usd + comision_usd)`, que es lo que salió del saldo.
- **La "recarga desde pesos" de los mockups** es una operación `conversion` (pesos → USD) cuyo `operacion_padre` es el envío que la motivó.
- **Rendimiento:** suma de `monto_destino` de conversiones a USD (lo guardado) frente a la suma de `monto_origen` en pesos (lo que habría quedado en pesos sin intereses).

| Tipo de operación (crédito e inversiones) | Montos en `OPERACION` | Asientos |
|---|---|---|
| `desembolso` | `monto_origen` = monto del crédito; `monto_destino` = monto neto acreditado (sin otorgamiento ni impuestos), ambos en la moneda del crédito; `comision_usd` = otorgamiento + impuestos en USD | `+monto_destino` en la cuenta de esa moneda |
| `pago_credito` | `monto_origen` = lo pagado, en la moneda del crédito | `−monto_origen`. La imputación (punitorio, interés, IVA, seguro, capital) va en `PAGO_CREDITO` |
| `suscripcion` | `monto_origen` = lo que se invierte (USD); `comision_usd` = comisión de suscripción | `−(monto_origen + comision_usd)` en la cuenta USD |
| `rescate` | `monto_origen` = valor bruto rescatado (USD); `comision_usd` = comisión de rescate | `+(monto_origen − comision_usd)` en la cuenta USD, el día de liquidación |

- **Deuda y cuotapartes no son cuentas.** `CUENTA.saldo` no puede ser negativo, y `/me/saldo` suma todas las cuentas. El libro mayor registra solo la pata de efectivo.
  - La deuda vive en `CREDITO` y `CUOTA`.
  - Las inversiones viven en `ORDEN_FONDO` y `POSICION_FONDO`.
  - La contabilidad de doble partida completa queda para el futuro (§3.3).
- **En los resúmenes:**
  - El desembolso **no** cuenta como "recibido".
  - El pago de cuota no es "gastado". Su parte de intereses, IVA y seguro se informa como costo del crédito.
  - Suscripciones y rescates son movimientos entre productos propios.

### 3.8 Crédito (fase C0, `docs/PLAN_CREDITO_E_INVERSIONES.md` §5)

**PERFIL_FINANCIERO**: perfil verificado por un asesor (KYC e ingresos) antes de usar la app. Uno por usuario.
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| usuario | FK → USUARIO, PK | No | |
| categoria_asesor | CHAR(1) | No | `A` a `E` |
| ingreso_mensual_verificado | DECIMAL(20,6) | No | En `moneda_ingreso` |
| moneda_ingreso | FK → MONEDA | No | Define la moneda del crédito: USD solo con ingresos en USD |
| fuente_ingreso | VARCHAR(30) | No | `freelance_exterior`, `cuenta_propia`, `empleo`, `remesas`, `otro` |
| obligaciones_mensuales | DECIMAL(20,6) | No | Otras deudas declaradas, en `moneda_ingreso` |
| perfil_inversor | VARCHAR(12) | No | `conservador`, `moderado`, `agresivo` (test del inversor) |
| verificado_por | VARCHAR(80) | No | Código del asesor (sintético) |
| verificado_en / vigente_hasta | TIMESTAMPTZ | No | `vigente_hasta > verificado_en` |
| creado_en / actualizado_en | TIMESTAMPTZ | No | |

No hay columnas de segmento, nacionalidad, género ni edad: **no pueden usarse para puntuar**.

**PARAMETRO_PAIS_CREDITO** (referencia, por país de residencia)
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| pais | FK → PAIS, PK | No | |
| iva_interes | DECIMAL(9,6) | No | Fracción sobre el interés (AR 0,21) |
| impuesto_desembolso | DECIMAL(9,6) | No | Fracción del monto (CO GMF 0,004) |
| tope_tea | DECIMAL(9,6) | Sí | Tope legal de la TEA (CO: tasa de usura). NULL = sin tope en el prototipo |
| dias_arrepentimiento | SMALLINT | No | |
| factor_punitorio | DECIMAL(9,6) | No | Punitorio = TNA × factor, con tope |
| fuente | VARCHAR(200) | No | Origen del valor. Todos son de referencia y se validan antes de un piloto |

**TARIFA_CREDITO** (referencia)
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| producto | VARCHAR(20) | No | `personal`, `constructor` (garantizado con ahorro) |
| categoria | CHAR(1) | No | `A` a `E` |
| moneda | FK → MONEDA | No | |
| tna | DECIMAL(9,6) | No | Tasa nominal anual |
| comision_otorgamiento | DECIMAL(9,6) | No | Fracción del monto |
| seguro_mensual | DECIMAL(9,6) | No | Seguro de saldo deudor, fracción mensual del saldo |
| monto_min / monto_max | DECIMAL(20,6) | No | En `moneda` |
| plazo_min_meses / plazo_max_meses | SMALLINT | No | |
| garantia | DECIMAL(9,6) | Sí | Solo `constructor`: monto máximo = garantía × ahorro |
| vigente_desde | TIMESTAMPTZ | No | |
| **Único** | (producto, categoria, moneda, vigente_desde) | | |

**EVALUACION_CREDITO**: cada cálculo de puntaje y límite, con sus factores. Queda para auditoría.
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| usuario | FK → USUARIO | No | |
| puntaje | SMALLINT | No | 0 a 1000 |
| categoria | CHAR(1) | No | `A` a `E` |
| factores | JSONB | No | `[{"factor", "puntos", "explicacion"}]` |
| moneda | FK → MONEDA | No | |
| ingreso_considerado / cuota_maxima / limite | DECIMAL(20,6) | No | En `moneda`. `limite` 0 = sin oferta |
| producto | VARCHAR(20) | Sí | Producto que se puede ofrecer; NULL si no hay oferta |
| version_reglas | VARCHAR(20) | No | |
| creada_en | TIMESTAMPTZ | No | |

**OFERTA_CREDITO**: condiciones firmes por 48 horas.
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| evaluacion | FK → EVALUACION_CREDITO | No | |
| usuario | FK → USUARIO | No | |
| producto / moneda | | No | |
| monto / plazo_meses | | No | |
| tna / tea / cft | DECIMAL(9,6) | No | CFT = TIR anual de los flujos, con impuestos, IVA y seguro |
| cuota | DECIMAL(20,6) | No | Primera cuota total |
| total_a_pagar | DECIMAL(20,6) | No | |
| otorgamiento / impuestos / monto_neto | DECIMAL(20,6) | No | `monto_neto = monto − otorgamiento − impuestos` |
| cronograma | JSONB | No | Cuotas previstas |
| estado | VARCHAR(20) | No | `ofrecida`, `aceptada`, `vencida`, `rechazada` |
| vence_en / creada_en | TIMESTAMPTZ | No | |
| clave_idempotencia | VARCHAR(64) | No | **Único** (usuario, clave_idempotencia) |

**CREDITO**
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| usuario | FK → USUARIO | No | |
| oferta | FK → OFERTA_CREDITO, UNIQUE | No | |
| producto / moneda / monto / plazo_meses / tna / tea / cft / cuota | | No | Copia de la oferta aceptada |
| saldo_capital | DECIMAL(20,6) | No | Caché: `monto − Σ capital pagado`, entre 0 y `monto` |
| estado | VARCHAR(20) | No | `vigente`, `en_mora`, `cancelado`, `arrepentido` |
| operacion_desembolso | FK → OPERACION, UNIQUE | No | Operación `desembolso` |
| cuenta_garantia / monto_garantia | | Sí | Solo `constructor` |
| debito_automatico | BOOLEAN | No | Lo autoriza la persona; es una regla fija, no un agente |
| otorgado_en | TIMESTAMPTZ | No | |
| cancelado_en | TIMESTAMPTZ | Sí | |
| creado_en / actualizado_en | TIMESTAMPTZ | No | |

**CUOTA**
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| credito | FK → CREDITO | No | |
| numero | SMALLINT | No | **Único** (credito, numero) |
| vencimiento | DATE | No | |
| capital / interes / iva / seguro | DECIMAL(20,6) | No | Desglose del sistema francés |
| punitorio | DECIMAL(20,6) | No | Lo devengado y registrado. Lo pendiente se calcula al consultar |
| pagado | DECIMAL(20,6) | No | |
| estado | VARCHAR(20) | No | `pendiente`, `pagada`, `vencida` |
| pagada_en | TIMESTAMPTZ | Sí | Obligatoria si `pagada` |

**PAGO_CREDITO**: imputación de cada pago.
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| operacion | FK → OPERACION, PK | No | Operación `pago_credito` |
| credito | FK → CREDITO | No | |
| monto | DECIMAL(20,6) | No | |
| imputacion | JSONB | No | `{"punitorio", "interes", "iva", "seguro", "capital", "cuotas": [...]}` |
| creado_en | TIMESTAMPTZ | No | |

### 3.9 Inversiones (fase C0, `docs/PLAN_CREDITO_E_INVERSIONES.md` §6)

**FONDO** (referencia): fondos simulados, con nombres propios.
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| codigo | VARCHAR(30) PK | No | `liquidez_usd`, `renta_fija_usd`, `acciones_ar_usd` |
| nombre | VARCHAR(80) | No | |
| tipo | VARCHAR(20) | No | `mercado_dinero`, `renta_fija`, `renta_variable` |
| moneda | FK → MONEDA | No | USD |
| riesgo | SMALLINT | No | 1 a 5 |
| perfil_minimo | VARCHAR(12) | No | `conservador`, `moderado`, `agresivo` |
| honorarios_anual | DECIMAL(9,6) | No | Ya descontados del valor cuota (informativo) |
| comision_suscripcion / comision_rescate | DECIMAL(9,6) | No | Fracción del monto |
| dias_rescate_penalizado | SMALLINT | No | Los rescates antes de estos días pagan `comision_rescate` |
| dias_liquidacion | SMALLINT | No | T+n hábiles |
| hora_corte / zona_horaria | TIME / VARCHAR(40) | No | |
| minimo | DECIMAL(20,6) | No | |
| categoria_referencia | VARCHAR(30) | No | Categoría de `ml/data/referencia/fondos_referencia.csv` |
| descripcion | VARCHAR(300) | No | |
| activo | BOOLEAN | No | |

**VALOR_CUOTA**: serie diaria (días hábiles).
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| fondo | FK → FONDO | No | |
| fecha | DATE | No | **PK** (fondo, fecha) |
| valor | DECIMAL(20,6) | No | |
| fuente | VARCHAR(20) | No | `argentinadatos` (sigue la variación real de su categoría) o `modelo` |

**ORDEN_FONDO**
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| id | UUID PK | No | |
| usuario / fondo | FK | No | |
| tipo | VARCHAR(20) | No | `suscripcion`, `rescate` |
| estado | VARCHAR(20) | No | `pendiente`, `concertada`, `liquidada`, `cancelada` |
| monto | DECIMAL(20,6) | Sí | En USD. Suscripción: lo invertido, al pedir. Rescate: el valor bruto, al concertar |
| cuotapartes / valor_cuota | DECIMAL(20,6) | Sí | Se fijan al concertar. En el rescate, las cuotapartes se piden desde el inicio |
| comision | DECIMAL(20,6) | No | |
| operacion | FK → OPERACION | Sí | Pata de efectivo: la suscripción al pedir, el rescate al liquidar |
| solicitada_en | TIMESTAMPTZ | No | |
| fecha_concertacion / fecha_liquidacion | DATE | Sí | |
| clave_idempotencia | VARCHAR(64) | No | **Único** (usuario, clave_idempotencia) |

**POSICION_FONDO**: caché, como `CUENTA.saldo`.
| Columna | Tipo | Nulo | Descripción |
|---|---|---|---|
| usuario / fondo | FK | No | **PK** (usuario, fondo) |
| cuotapartes | DECIMAL(20,6) | No | `≥ 0`. Es la Σ de cuotapartes de suscripciones liquidadas menos los rescates concertados |
| costo_total | DECIMAL(20,6) | No | Para el costo promedio |
| actualizado_en | TIMESTAMPTZ | No | |

---

## 4. Cómo se calculan los datos de las pantallas

| Pantalla o regla | Fuente |
|---|---|
| Saldos | `CUENTA.saldo` (y `TASA_CAMBIO` vigente para el total en USD) |
| Resumen del mes | `OPERACION` completadas, agrupadas por `tipo`, filtradas por mes |
| En qué se fue la plata | `OPERACION` de tipo `gasto` y `envio`, agrupadas por `categoria` |
| Por destinatario | `OPERACION` de tipo `envio` agrupadas por `destinatario` |
| Rendimiento | Conversiones a USD (`OPERACION` tipo `conversion`) + `TASA_CAMBIO` histórica y actual |
| Cobro duplicado | Dos `gasto` del mismo `comercio` con `es_suscripcion` y mismo monto en el mismo mes |
| Perfil de riesgo | Envíos completados del usuario, `DESTINATARIO.fecha_alta`, `DISPOSITIVO` |
| R8 fraccionamiento | Suma de `OPERACION` al mismo destinatario nuevo en 24 h |

---

## 5. Implementación en Django (para el backend)

| Tipo lógico | Campo de Django |
|---|---|
| UUID PK | `UUIDField(primary_key=True, default=uuid.uuid4, editable=False)` |
| DECIMAL(20,6) | `DecimalField(max_digits=20, decimal_places=6)` |
| TIMESTAMPTZ | `DateTimeField` con `USE_TZ = True` y `TIME_ZONE = "UTC"` |
| Valores cerrados | `CharField(choices=...)` con `TextChoices` |
| JSON | `JSONField` (en PostgreSQL se guarda como `JSONB`) |
| Catálogos con código | `CharField(primary_key=True)` |

- Agrupar en apps: `referencia` (país, moneda, categoría, comercio, tasa), `cuentas` (usuario, cuenta, dispositivo, destinatario, preferencia), `operaciones` (operación, asiento), `riesgo` (evaluación, reporte), `telegram` (token, vínculo, notificación).
- La lógica que crea operaciones y asientos va en un **servicio** (`operaciones/servicios.py`) dentro de `transaction.atomic()`, nunca repartida en las vistas.
- **Escalar en PostgreSQL:** cuando crezca el volumen, particionar `OPERACION` y `ASIENTO` por fecha y agregar réplicas de lectura. El modelo no cambia.

---

## 6. Datos sintéticos: archivos que exporta el generador

Un CSV por tabla, con exactamente estas columnas, en `ml/data/semilla/` (set mínimo) y `ml/data/completo/`:

`pais.csv`, `moneda.csv`, `categoria.csv`, `comercio.csv`, `tasa_cambio.csv`, `usuario.csv`, `cuenta.csv`, `dispositivo.csv`, `destinatario.csv`, `operacion.csv`, `asiento.csv`, `reporte_fraude.csv`

- `reporte_fraude.csv` solo tiene `origen = sintetico`.
- `tasa_cambio.csv` y `asiento.csv` **no traen la columna `id`** (es autoincremental). La carga idempotente usa sus claves naturales: `(moneda, vigente_desde)` y `(operacion, cuenta)`.
- `asiento.csv` no trae `saldo_resultante`: lo calcula el trigger. Las filas vienen **en orden cronológico** para que los saldos nunca queden negativos al cargarlas.
- En `operacion.csv`, una operación padre siempre aparece **antes** que sus hijas (por la clave foránea).
- **Contraseñas:** nunca en los CSV ni en `mandale.usuario`. Viven solo en `public.auth_user` (hash Argon2). `cargar_semilla` crea el usuario de Django de Valeria con la contraseña de `DEMO_PASSWORD` y llena `usuario.auth_user_id`.
- Nombres de columnas en los CSV: los de este documento con sufijo `_id` en las claves foráneas (`usuario_id`, `cuenta_id`, `destinatario_id`…); las que apuntan a catálogos con código (`moneda`, `pais`, `categoria`) se quedan sin sufijo.
- El set mínimo de Valeria reproduce exactamente los números de los mockups. Saldos finales: **1.941,50 USD** y **1.629.400 ARS** (≈ 3.105,36 USD en total con la tasa vigente de 1.400 ARS/USD).
- Generación: `python ml/generar_datos.py --modo ambos` crea `ml/data/semilla/` (solo Valeria) y `ml/data/completo/` (Valeria + 300 usuarios con episodios de estafa). El script verifica la integridad y las cifras de Valeria antes de escribir.
- El comando `cargar_semilla` de Django los carga en orden de dependencias (referencia → usuarios → cuentas → operaciones → asientos → reportes).
