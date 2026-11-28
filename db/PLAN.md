# Plan de trabajo para agente de IA: base de datos de Mándale en PostgreSQL

> Instrucciones para un agente de programación (Claude Code, Cursor, Codex u otro).
> Objetivo: implementar el modelo de datos de `docs/modelo_datos.md` en **PostgreSQL**
> con scripts SQL (esquema, datos de referencia, triggers, vistas, consultas y pruebas).
> Léelo completo antes de escribir código. Trabaja por hitos, en orden.

---

## 0. Contexto

Mándale es un prototipo de hackatón: una PWA para gestionar y enviar plata entre países,
con antifraude. Todos los datos son **simulados**.

- **Motor:** PostgreSQL 16, en su propio contenedor (`db`) dentro de `docker-compose`.
- **Backend:** Django + DRF. Las tablas del negocio se crean con **estos scripts SQL** (fuente de verdad del esquema). Django las usa con modelos `managed = False`. Las tablas propias de Django (auth, admin, sessions) salen de `migrate`.
- **Esquemas de PostgreSQL:** las tablas del negocio van en el esquema `mandale`; las de Django quedan en `public`. Así no se mezclan.
- **Modelo de referencia:** `docs/modelo_datos.md`. Si algo de este plan lo contradice, **gana el documento**; anota la diferencia en `db/PENDIENTES.md`.

---

## 1. Reglas para el agente

1. **No inventes tablas ni columnas** fuera de `docs/modelo_datos.md` (solo las marcadas MVP). Si necesitas algo, anótalo en `db/PENDIENTES.md`.
2. **Nombres en español, `snake_case`, tablas en singular**, igual que el documento.
3. **Scripts idempotentes:** `CREATE ... IF NOT EXISTS`, `CREATE OR REPLACE VIEW/FUNCTION`, `DROP TRIGGER IF EXISTS` antes de `CREATE TRIGGER`, y datos de referencia con `ON CONFLICT DO NOTHING`.
4. **Integridad en la base:** claves foráneas, `UNIQUE`, `NOT NULL` y `CHECK` para todos los valores cerrados.
5. **Montos siempre `NUMERIC(20,6)`**, nunca `real`, `double precision` ni `money`.
6. **Fechas siempre `TIMESTAMPTZ`**, y la sesión en UTC.
7. **Cada script en una transacción** (`BEGIN; ... COMMIT;`).
8. **Cada hito termina con** sus pruebas pasando (`pytest`) y un commit (`feat(db): ...`).
9. **No incluir datos de usuarios** en los scripts de esquema: vienen solo de los CSV del generador.
10. **Ninguna contraseña en el repositorio:** todo por variables de entorno.

---

## 2. Estructura de archivos

```
db/
├── sql/
│   ├── 000_base.sql             # esquema "mandale", extensiones, zona horaria
│   ├── 010_referencia.sql       # pais, moneda, categoria, comercio, tasa_cambio
│   ├── 020_cuentas.sql          # usuario, cuenta, dispositivo, destinatario, preferencia
│   ├── 030_operaciones.sql      # operacion, asiento
│   ├── 040_riesgo.sql           # evaluacion_riesgo, reporte_fraude
│   ├── 050_canales.sql          # token_vinculacion, vinculo_telegram, notificacion
│   ├── 060_funciones.sql        # funciones PL/pgSQL y triggers
│   ├── 070_vistas.sql           # vistas para pantallas y riesgo
│   ├── 080_datos_referencia.sql # países, monedas, categorías
│   └── 090_permisos.sql         # roles y permisos
├── consultas/
│   └── consultas.sql            # consultas con nombre y parámetros
├── herramientas/
│   ├── crear_bd.py              # aplica los scripts en orden (idempotente)
│   ├── cargar_csv.py            # carga los CSV del generador con COPY
│   ├── verificar.py             # chequeos de integridad
│   ├── consultas.py             # lee consultas.sql por nombre
│   ├── respaldar.sh             # pg_dump
│   └── reiniciar_demo.sh        # restaura respaldos/semilla.dump (Hito 11)
├── tests/
│   ├── conftest.py              # base de pruebas temporal
│   ├── test_esquema.py
│   ├── test_integridad.py
│   ├── test_triggers.py
│   ├── test_vistas.py
│   ├── test_carga.py
│   ├── test_permisos.py
│   ├── test_decisiones.py       # Hito 11
│   └── test_semilla_valeria.py
├── Dockerfile.pruebas           # servicio pruebas_db (perfil "pruebas")
├── requirements-dev.txt
├── README.md
└── PENDIENTES.md
```

Librería de Python para las herramientas: `psycopg` (versión 3), con `psycopg[binary]`.

---

## 3. Tipos y convenciones

| Tipo lógico | PostgreSQL | Nota |
|---|---|---|
| UUID | `UUID` con `DEFAULT gen_random_uuid()` | Función incluida en PostgreSQL 13+, sin extensiones |
| ID autoincremental | `BIGINT GENERATED ALWAYS AS IDENTITY` | `tasa_cambio`, `asiento` |
| Monto | `NUMERIC(20,6)` | Exacto, sin redondeo |
| Fecha y hora | `TIMESTAMPTZ` | Siempre UTC |
| Booleano | `BOOLEAN` | |
| JSON | `JSONB` | Permite índices y consultas sobre el contenido |
| Valores cerrados | `TEXT` con `CHECK (x IN (...))` | Más fácil de modificar que `ENUM` |
| Texto | `TEXT` con `CHECK (length(x) <= n)` donde importe | |

**Columnas comunes** en tablas transaccionales: `creado_en TIMESTAMPTZ NOT NULL DEFAULT now()` y `actualizado_en TIMESTAMPTZ NOT NULL DEFAULT now()` (actualizado por trigger).

**`000_base.sql`:**
```sql
BEGIN;
CREATE SCHEMA IF NOT EXISTS mandale;
SET search_path = mandale, public;
COMMIT;
```
La zona horaria **no** va aquí: PostgreSQL no acepta `ALTER DATABASE CURRENT`. `crear_bd.py` ejecuta
`ALTER DATABASE <POSTGRES_DB> SET timezone TO 'UTC'` y cada conexión de las herramientas hace `SET TIME ZONE 'UTC'`.
Todos los scripts siguientes empiezan con `SET search_path = mandale, public;`.

---

## 4. Valores cerrados (usar exactamente estos)

| Columna | Valores |
|---|---|
| `usuario.segmento` | `migrante`, `freelancer`, `familia` |
| `usuario.estado` | `activo`, `bloqueado`, `cerrado` |
| `cuenta.tipo` | `principal`, `ahorro` |
| `destinatario.relacion` | `familia`, `amigo`, `trabajo`, `otro` |
| `destinatario.metodo` | `billetera`, `cuenta_bancaria`, `qr` |
| `destinatario.estado` | `activo`, `bloqueado`, `reportado` |
| `operacion.tipo` | `ingreso`, `envio`, `gasto`, `recarga`, `conversion` |
| `operacion.estado` | `pendiente`, `pausada`, `completada`, `cancelada`, `fallida` |
| `operacion.ruta` | `dolar_digital_qr`, `transferencia_bancaria` (o NULL) |
| `evaluacion_riesgo.nivel` | `bajo`, `medio`, `alto` |
| `evaluacion_riesgo.decision` | `confirmo`, `cancelo`, `espero`, `envio_parcial` (o NULL) |
| `evaluacion_riesgo.proposito` | `familia`, `compra`, `servicio`, `trabajo`, `inversion`, `pedido_por_mensaje` (o NULL) |
| `reporte_fraude.origen` | `sintetico`, `usuario`, `analista` |
| `reporte_fraude.tipo_estafa` | `falso_familiar`, `falso_reclutador`, `inversion_falsa`, `cuenta_tomada`, `falso_vendedor`, `falso_soporte` (o NULL) |
| `notificacion.canal` | `telegram`, `push`, `email` |
| `notificacion.estado` | `pendiente`, `enviada`, `fallida` |

**Reglas de coherencia** (`CHECK` en `operacion`):
- `envio` → `destinatario_id` NOT NULL y `comercio_id` NULL
- `gasto` → `comercio_id` NOT NULL y `destinatario_id` NULL
- `ingreso`, `recarga`, `conversion` → `destinatario_id` y `comercio_id` NULL
- `estado = 'pausada'` → `disponible_desde` NOT NULL
- `estado = 'completada'` → `completada_en` NOT NULL
- `(moneda_destino IS NULL) = (monto_destino IS NULL)`
- Montos de origen y USD `> 0`; `comision_usd >= 0`

---

## 5. Hitos

### Hito 1. Base, referencia y herramienta de creación
- `000_base.sql` y `010_referencia.sql`: `pais`, `moneda`, `categoria`, `comercio`, `tasa_cambio`, con PK, FK, `CHECK` e índice `tasa_cambio (moneda, vigente_desde DESC)`.
- `herramientas/crear_bd.py`: lee `DATABASE_ADMIN_URL`, aplica todos los `.sql` de `db/sql/` en orden numérico y termina con error claro si alguno falla. Se puede ejecutar muchas veces sin efectos.

**Aceptación:** `test_esquema.py` verifica que el esquema `mandale` y las 5 tablas existen.

### Hito 2. Usuarios y cuentas
- `020_cuentas.sql`: `usuario`, `cuenta`, `dispositivo`, `destinatario`, `preferencia`.
- `usuario.email` `VARCHAR(254) NOT NULL UNIQUE` con `CHECK (email = lower(email))`.
- `usuario.auth_user_id INTEGER UNIQUE NULL REFERENCES public.auth_user(id) ON DELETE SET NULL`. La tabla `public.auth_user` la crea `python manage.py migrate`, por eso **Django migra antes** de aplicar estos scripts (hito 10). En las pruebas, crear una tabla mínima `public.auth_user (id SERIAL PRIMARY KEY)` si no existe.
- `UNIQUE (usuario_id, moneda, tipo)` en `cuenta`; `UNIQUE (usuario_id, huella_hash)` en `dispositivo`.
- `cuenta.saldo NUMERIC(20,6) NOT NULL DEFAULT 0 CHECK (saldo >= 0)` y `cuenta.version INTEGER NOT NULL DEFAULT 0`.
- Índices: `destinatario (usuario_id, fecha_alta)` y `destinatario (identificador_hash)`.

**Aceptación:** pruebas que rechazan una cuenta duplicada, un `segmento` inválido y un destinatario con usuario inexistente.

### Hito 3. Operaciones y libro mayor
- `030_operaciones.sql`: `operacion` (con todas las reglas de la sección 4) y `asiento`.
- `UNIQUE (usuario_id, clave_idempotencia)` en `operacion`.
- `operacion_padre_id UUID REFERENCES operacion(id)`.
- Índices:
  - `operacion (usuario_id, fecha DESC)`
  - `operacion (usuario_id, tipo, fecha)`
  - `operacion (usuario_id, destinatario_id, fecha)`
  - Parcial: `operacion (disponible_desde) WHERE estado = 'pausada'`
  - `asiento (cuenta_id, creado_en)` y `asiento (operacion_id)`
  - `UNIQUE (operacion_id, cuenta_id)` en `asiento`

**Aceptación:** pruebas que rechazan un `envio` sin destinatario, un `gasto` con destinatario, una `pausada` sin `disponible_desde` y una clave de idempotencia repetida.

### Hito 4. Funciones y triggers (PL/pgSQL)
- `060_funciones.sql`:
  - **`fn_aplicar_asiento()` (BEFORE INSERT en `asiento`):** bloquea la fila de la cuenta (`SELECT ... FOR UPDATE`), calcula el saldo nuevo, rechaza con `RAISE EXCEPTION 'saldo_insuficiente'` si queda negativo, guarda `NEW.saldo_resultante` y actualiza `cuenta.saldo` y `cuenta.version`.
  - **`fn_asiento_inmutable()` (BEFORE UPDATE OR DELETE en `asiento`):** siempre rechaza (`'asiento_inmutable'`). Las correcciones se hacen con un asiento inverso.
  - **`fn_actualizado_en()`:** actualiza `actualizado_en` en `operacion`, `cuenta`, `destinatario` y `usuario`.
  - **`fn_registrar_operacion(...)`** (opcional pero recomendado): función que, en una transacción, inserta la operación y sus asientos. El backend puede llamarla para no repartir la lógica contable.
- Por el bloqueo de fila, dos envíos simultáneos de la misma cuenta no pueden dejar el saldo negativo.

**Aceptación:** pruebas de que el saldo cambia al insertar asientos, que se rechaza un saldo negativo, que no se puede editar ni borrar un asiento y que dos inserciones concurrentes sobre la misma cuenta dejan el saldo correcto.

### Hito 5. Riesgo y canales
- `040_riesgo.sql`: `evaluacion_riesgo` (`puntaje SMALLINT CHECK (puntaje BETWEEN 0 AND 100)`, campos `JSONB`, `probabilidad_modelo NUMERIC(5,4)`) y `reporte_fraude`. Índice `(nivel, creado_en)`.
- `050_canales.sql`: `token_vinculacion` (`token_hash` único), `vinculo_telegram` con índice único parcial `(chat_id) WHERE activo`, y `notificacion`.

**Aceptación:** pruebas de puntaje fuera de rango rechazado y de dos vínculos activos con el mismo `chat_id` rechazados.

### Hito 6. Datos de referencia
- `080_datos_referencia.sql`:
  - Países: `AR`, `BO`, `BR`, `CL`, `CO`, `PE`
  - Monedas: `USD` (2 decimales), `USDT` (6, digital), `ARS`, `BOB`, `BRL`, `CLP`, `COP`, `PEN`
  - Categorías: `envios`, `arriendo`, `servicios`, `compras`, `suscripciones`, `ingresos`, `conversiones`

**Aceptación:** 6 países, 8 monedas y 7 categorías; ejecutar el script dos veces no duplica nada.

### Hito 7. Carga de CSV
- `herramientas/cargar_csv.py <carpeta_csv>` (usa `DATABASE_ADMIN_URL`):
  - Carga con **`COPY ... FROM STDIN`** (mucho más rápido que `INSERT` fila a fila).
  - Orden: `comercio`, `tasa_cambio`, `usuario`, `cuenta`, `dispositivo`, `destinatario`, `operacion`, `asiento`, `reporte_fraude`.
  - **Asientos históricos:** cargar las cuentas con `saldo = 0` y dejar que el trigger acumule el saldo al insertar los asientos en orden cronológico. Como `COPY` dispara triggers fila a fila, el orden del CSV debe ser cronológico por cuenta.
  - Todo en una transacción: si algo falla, no se carga nada y se informa el archivo, la fila y el motivo.
  - Idempotente: si los `id` ya existen, no duplica (cargar en tablas temporales y luego `INSERT ... ON CONFLICT DO NOTHING`). `tasa_cambio.csv` y `asiento.csv` no traen `id`: usar sus claves naturales `(moneda, vigente_desde)` y `(operacion_id, cuenta_id)`.
  - Semántica de montos y asientos: sección 3.7 de `docs/modelo_datos.md`.
- **Nunca `INSERT ... ON CONFLICT DO NOTHING` en `asiento`:** el trigger `BEFORE INSERT` suma el saldo antes de detectar el duplicado. Filtrar los existentes con `NOT EXISTS` (o crear asientos solo con `fn_registrar_operacion`).
- Este script lo reutiliza el comando de Django `cargar_semilla`.

**Aceptación:** carga `ml/data/semilla/` sin errores y `verificar.py` pasa.

### Hito 8. Vistas y consultas
- `070_vistas.sql`:

| Vista | Columnas principales | Para |
|---|---|---|
| `v_movimiento` | id, usuario_id, fecha, tipo, estado, categoria, descripcion, contraparte, monto_usd con signo | Movimientos |
| `v_resumen_mensual` | usuario_id, mes (`date_trunc('month', fecha)`), recibido, n_recibidos, enviado, n_envios, gastado, n_gastos, comisiones | Inicio, `/resumen` |
| `v_gasto_por_categoria` | usuario_id, mes, categoria, total | "En qué se fue tu plata" |
| `v_por_destinatario` | usuario_id, anio, destinatario_id, nombre, total, n_envios, comisiones | Por destinatario |
| `v_cobro_duplicado` | usuario_id, comercio_id, mes, monto, veces (>1) | Alerta de cobro duplicado |
| `v_tasa_vigente` | moneda, unidades_por_usd, vigente_desde (`DISTINCT ON (moneda)`) | Conversión |
| `v_saldo` | usuario_id, moneda, saldo, saldo_usd | Saldos |
| `v_perfil_envios` | usuario_id, n_envios, promedio_usd, **umbral_p95** (`percentile_cont(0.95) WITHIN GROUP (ORDER BY monto_usd)`), paises_conocidos (`array_agg(DISTINCT ...)`) | Perfil de riesgo |

  Solo cuentan operaciones `completada`. Con PostgreSQL, **el percentil 95 sí se calcula en SQL**. La regla "300 USD si hay menos de 5 envíos" se aplica en la vista con `CASE`.

- `consultas/consultas.sql`: consultas con nombre y parámetros `%(nombre)s` (estilo psycopg), por ejemplo:

```sql
-- name: total_a_destinatario_24h   (regla R8)
SELECT COALESCE(SUM(monto_usd), 0) AS total
FROM mandale.operacion
WHERE usuario_id = %(usuario_id)s
  AND destinatario_id = %(destinatario_id)s
  AND tipo = 'envio'
  AND estado IN ('completada', 'pausada', 'pendiente')
  AND fecha >= now() - interval '24 hours';
```

  Consultas mínimas: `resumen_mes`, `movimientos` (límite y filtro de categoría), `gasto_por_categoria`, `por_destinatario`, `saldos`, `cobros_duplicados`, `perfil_envios`, `total_a_destinatario_24h`, `destinatario_es_conocido`, `dispositivo_es_conocido`, `conversiones_a_usd`.

**Aceptación:** `test_vistas.py` y `test_semilla_valeria.py` en verde; `EXPLAIN` de `resumen_mes` y `movimientos` usa los índices (no `Seq Scan` sobre `operacion` con la semilla completa).

### Hito 9. Roles y permisos
- `090_permisos.sql`:
  - `mandale_app` (lo usa Django): `SELECT, INSERT, UPDATE` en las tablas del esquema; **sin `DELETE` sobre `asiento` ni `operacion`**; `EXECUTE` en las funciones.
  - `mandale_lectura` (para análisis o el notebook): solo `SELECT` en las vistas.
  - Las contraseñas no van en el script: se asignan desde `crear_bd.py` con variables de entorno.

**Aceptación:** prueba de que `mandale_lectura` no puede insertar y de que `mandale_app` no puede borrar asientos.

### Hito 10. Integración con Django y contenedores (coordinar con backend)
Documentar en `db/README.md`:
1. **Orden de arranque del contenedor `app`:** esperar a que `db` esté listo → `python manage.py migrate` (tablas de Django en `public`, incluidas `auth_user` y la lista negra de tokens) → `python db/herramientas/crear_bd.py` (esquema `mandale`, que referencia `public.auth_user`) → `python manage.py cargar_semilla` (datos y usuario de Django de Valeria) → Gunicorn.
2. **Modelos de Django** de estas tablas con `managed = False` y `db_table = 'mandale"."operacion'` (o `search_path` en `OPTIONS`; ver sección 7). Borrador con `python manage.py inspectdb --database default` y ajuste a mano.
3. **Respaldos:** `herramientas/respaldar.sh` con `pg_dump -Fc`.
4. **No** escribir modelos ni vistas de Django: es tarea del backend.

### Hito 11. Ajustes por decisiones (`docs/DECISIONES.md`)
1. Índice único parcial de vínculo de Telegram activo por `usuario_id` (D4), con prueba.
2. `creado_en` y `actualizado_en` en `preferencia` (D7) con `ADD COLUMN IF NOT EXISTS`, con prueba de que `crear_bd.py` sigue siendo repetible sobre una base anterior.
3. `herramientas/reiniciar_demo.sh` y el respaldo de referencia `respaldos/semilla.dump` (D2), con prueba de que las cifras vuelven a las de la §12 del contrato.

**Aceptación:** todas las pruebas en verde (179 + las nuevas), `verificar.py` 6 de 6, commit pequeño.

---

## 6. Ejemplo de estilo esperado

```sql
BEGIN;
SET search_path = mandale, public;

CREATE TABLE IF NOT EXISTS operacion (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id          UUID NOT NULL REFERENCES usuario(id),
    tipo                TEXT NOT NULL CHECK (tipo IN ('ingreso','envio','gasto','recarga','conversion')),
    estado              TEXT NOT NULL CHECK (estado IN ('pendiente','pausada','completada','cancelada','fallida')),
    monto_origen        NUMERIC(20,6) NOT NULL CHECK (monto_origen > 0),
    moneda_origen       VARCHAR(4) NOT NULL REFERENCES moneda(codigo),
    monto_destino       NUMERIC(20,6) CHECK (monto_destino > 0),
    moneda_destino      VARCHAR(4) REFERENCES moneda(codigo),
    monto_usd           NUMERIC(20,6) NOT NULL CHECK (monto_usd > 0),
    tasa_aplicada       NUMERIC(20,6),
    comision_usd        NUMERIC(20,6) NOT NULL DEFAULT 0 CHECK (comision_usd >= 0),
    ruta                TEXT CHECK (ruta IN ('dolar_digital_qr','transferencia_bancaria')),
    destinatario_id     UUID REFERENCES destinatario(id),
    comercio_id         UUID REFERENCES comercio(id),
    categoria           TEXT REFERENCES categoria(codigo),
    descripcion         TEXT CHECK (length(descripcion) <= 200),
    mensaje             TEXT CHECK (length(mensaje) <= 200),
    dispositivo_id      UUID REFERENCES dispositivo(id),
    operacion_padre_id  UUID REFERENCES operacion(id),
    disponible_desde    TIMESTAMPTZ,
    clave_idempotencia  TEXT NOT NULL,
    fecha               TIMESTAMPTZ NOT NULL,
    completada_en       TIMESTAMPTZ,
    creado_en           TIMESTAMPTZ NOT NULL DEFAULT now(),
    actualizado_en      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_operacion_idempotencia UNIQUE (usuario_id, clave_idempotencia),
    CONSTRAINT ck_envio      CHECK (tipo <> 'envio' OR (destinatario_id IS NOT NULL AND comercio_id IS NULL)),
    CONSTRAINT ck_gasto      CHECK (tipo <> 'gasto' OR (comercio_id IS NOT NULL AND destinatario_id IS NULL)),
    CONSTRAINT ck_sin_contraparte CHECK (tipo NOT IN ('ingreso','recarga','conversion')
                                         OR (destinatario_id IS NULL AND comercio_id IS NULL)),
    CONSTRAINT ck_pausada    CHECK (estado <> 'pausada' OR disponible_desde IS NOT NULL),
    CONSTRAINT ck_completada CHECK (estado <> 'completada' OR completada_en IS NOT NULL),
    CONSTRAINT ck_destino    CHECK ((moneda_destino IS NULL) = (monto_destino IS NULL))
);

CREATE INDEX IF NOT EXISTS ix_operacion_usuario_fecha      ON operacion (usuario_id, fecha DESC);
CREATE INDEX IF NOT EXISTS ix_operacion_usuario_tipo_fecha ON operacion (usuario_id, tipo, fecha);
CREATE INDEX IF NOT EXISTS ix_operacion_usuario_dest_fecha ON operacion (usuario_id, destinatario_id, fecha);
CREATE INDEX IF NOT EXISTS ix_operacion_pausadas           ON operacion (disponible_desde) WHERE estado = 'pausada';
COMMIT;
```

> `moneda.codigo` es `VARCHAR(4)` para admitir `USDT`; todas las columnas que la referencian también son `VARCHAR(4)`.

---

## 7. Configuración de Django para el esquema `mandale`

```python
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ["POSTGRES_DB"],
        "USER": os.environ["POSTGRES_APP_USER"],
        "PASSWORD": os.environ["POSTGRES_APP_PASSWORD"],
        "HOST": os.environ.get("POSTGRES_HOST", "db"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        "OPTIONS": {"options": "-c search_path=mandale,public"},
    }
}
```

Con `search_path`, los modelos `managed = False` usan `db_table = "operacion"` sin prefijo, y las tablas de Django se crean en `public`.

---

## 8. Chequeos de integridad (`herramientas/verificar.py`)

Cada consulta **debe devolver 0 filas**:

1. Cuentas cuyo `saldo` ≠ suma de sus asientos.
2. Operaciones `completada` de tipo `envio` o `gasto` sin asientos.
3. Asientos con `saldo_resultante` negativo.
4. Destinatarios cuya `fecha_alta` es posterior a su primer envío.
5. Monedas usadas en operaciones sin tasa en `tasa_cambio`.
6. Operaciones `pausada` con `disponible_desde` vencido hace más de 24 h (aviso, no error).

Salida: lista de chequeos con OK o FALLA y las primeras filas problemáticas.

---

## 9. Pruebas

- **Base de pruebas:** `conftest.py` crea una base temporal (`mandale_test_<aleatorio>`) en el PostgreSQL local de `docker compose`, aplica los scripts, carga la semilla y la borra al terminar. Alternativa: `testcontainers` con PostgreSQL 16.
- **Semilla de Valeria** (`test_semilla_valeria.py`), cifras exactas de los mockups:

| Consulta | Resultado esperado |
|---|---|
| `resumen_mes` (Valeria, 2026-11) | recibido 2.400 (2 pagos); enviado 400 (2 envíos); gastado 610 (9 cobros) |
| `por_destinatario` (Valeria, 2026, Mamá) | 2.200 USD en 11 envíos; comisiones 5,50 |
| `cobros_duplicados` (Valeria, 2026-11) | 1 fila: suscripción de música, 11,99, 2 veces |
| `saldos` (Valeria) | 1.941,50 USD y 1.629.400 ARS |
| `conversiones_a_usd` (Valeria, desde 2026-03-01) | suma 500 USD por 574.000 ARS (incluye la recarga de 80,10 USD del 5 nov) |
| `verificar.py` | todos los chequeos OK |

Si la semilla aún no existe, marcar las pruebas con `pytest.mark.skip(reason="falta semilla")` y anotarlo en `PENDIENTES.md`.

---

## 10. Fuera del alcance

- Modelos, serializers o vistas de Django
- Tablas marcadas "Futuro" en `docs/modelo_datos.md`
- Generar datos sintéticos (`ml/generar_datos.py`)
- Reglas de riesgo (van en `backend/apps/riesgo/`, en Python)
- Réplicas, particionamiento y alta disponibilidad (producción)

---

## 11. Definición de terminado

- [ ] Hitos 1 a 10 completos con `pytest` en verde
- [ ] `crear_bd.py` crea todo desde cero y es idempotente
- [ ] `cargar_csv.py` carga la semilla y `verificar.py` pasa
- [ ] Las cifras de Valeria coinciden con los mockups
- [ ] Roles `mandale_app` y `mandale_lectura` funcionando
- [ ] `db/README.md`: creación, carga, respaldos, integración con Django y contenedores
- [ ] `db/PENDIENTES.md` con decisiones abiertas
