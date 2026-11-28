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
| codigo | VARCHAR(30) PK | No | `envios`, `arriendo`, `servicios`, `compras`, `suscripciones`, `ingresos`, `conversiones` |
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
| tipo | VARCHAR(20) | No | `ingreso`, `envio`, `gasto`, `recarga`, `conversion` |
| estado | VARCHAR(20) | No | `pendiente`, `pausada`, `completada`, `cancelada`, `fallida` |
| monto_origen | DECIMAL(20,6) | No | Siempre positivo |
| moneda_origen | FK → MONEDA | No | |
| monto_destino | DECIMAL(20,6) | Sí | Lo que llega (envíos y conversiones) |
| moneda_destino | FK → MONEDA | Sí | |
| monto_usd | DECIMAL(20,6) | No | Equivalente en USD al momento: base para reportes y riesgo |
| tasa_aplicada | DECIMAL(20,6) | Sí | Tasa usada (copia, no FK: la tasa histórica no cambia) |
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
| tipo | VARCHAR(30) | No | `envio_entregado`, `cobro_duplicado`, `pausa_lista` |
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
| `conversion` (entre cuentas propias) | `monto_origen` + `moneda_origen` (sale), `monto_destino` + `moneda_destino` (entra), `tasa_aplicada` = unidades de origen por unidad de destino | `−monto_origen` en la cuenta origen y `+monto_destino` en la cuenta destino |
| `envio` | `monto_origen` = lo enviado **sin** comisión; `comision_usd` aparte; `monto_destino` en la moneda del destinatario | `−(monto_origen + comision_usd)` en la cuenta USD |
| `gasto` (cobro con tarjeta) | `monto_origen` y `monto_usd` | `−monto_origen` en la cuenta de esa moneda |

- **"Enviaste" en los resúmenes** = suma de `monto_usd` de los envíos (sin comisión). Las comisiones se muestran aparte.
- **En la lista de movimientos** el envío se muestra como `−(monto_usd + comision_usd)`, que es lo que salió del saldo.
- **La "recarga desde pesos" de los mockups** es una operación `conversion` (pesos → USD) cuyo `operacion_padre` es el envío que la motivó.
- **Rendimiento:** suma de `monto_destino` de conversiones a USD (lo guardado) frente a la suma de `monto_origen` en pesos (lo que habría quedado en pesos sin intereses).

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
