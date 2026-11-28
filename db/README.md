# db/: base de datos de Mándale (PostgreSQL 16)

Esquema `mandale` con las tablas del negocio, creado con scripts SQL (fuente de verdad del esquema).
Django usa estas tablas sin crearlas (`managed = False`); sus propias tablas (auth, admin, sesiones,
lista negra de JWT) quedan en `public`.

- Plan de trabajo: [PLAN.md](PLAN.md) · Modelo de datos: [../docs/modelo_datos.md](../docs/modelo_datos.md)
- Contrato de la API: [../docs/contratos_api.md](../docs/contratos_api.md)
- Decisiones y temas abiertos: [PENDIENTES.md](PENDIENTES.md) · Decisiones vigentes: [../docs/DECISIONES.md](../docs/DECISIONES.md)

## Estructura

```
db/
├── sql/                     # se aplican en orden numérico; cada uno en una transacción e idempotente
│   ├── 000_base.sql             esquema mandale
│   ├── 010_referencia.sql       moneda, pais, categoria, comercio, tasa_cambio
│   ├── 020_cuentas.sql          usuario, cuenta, dispositivo, destinatario, preferencia
│   ├── 030_operaciones.sql      operacion, asiento (libro mayor)
│   ├── 040_riesgo.sql           evaluacion_riesgo, reporte_fraude
│   ├── 050_canales.sql          token_vinculacion, vinculo_telegram (un chat activo por persona), notificacion
│   ├── 060_funciones.sql        triggers del libro mayor y fn_registrar_operacion
│   ├── 070_vistas.sql           8 vistas para pantallas y riesgo
│   ├── 080_datos_referencia.sql 6 países, 8 monedas, 7 categorías
│   └── 090_permisos.sql         roles mandale_app y mandale_lectura
├── consultas/consultas.sql  # 11 consultas con nombre (%(parametro)s)
├── herramientas/
│   ├── crear_bd.py              aplica sql/ y asigna contraseñas de los roles
│   ├── cargar_csv.py            carga los CSV del generador con COPY
│   ├── verificar.py             6 chequeos de integridad
│   ├── consultas.py             lee consultas.sql por nombre
│   ├── respaldar.sh             pg_dump -Fc
│   └── reiniciar_demo.sh        restaura respaldos/semilla.dump (reinicio de la demo)
├── tests/                   # pytest contra el servicio db del docker compose
├── Dockerfile.pruebas, requirements-dev.txt
└── PENDIENTES.md
```

## 1. Orden de arranque del contenedor `app`

`backend/entrypoint.sh` hace, en este orden (todo idempotente: se repite en cada arranque sin efectos):

1. **Esperar a PostgreSQL** (docker compose ya espera el healthcheck de `db`; esto es respaldo).
2. **`python manage.py migrate`**: tablas de Django en `public`, incluida `auth_user`. Va primero
   porque `mandale.usuario.auth_user_id` referencia `public.auth_user`.
3. **`python db/herramientas/crear_bd.py`**: con `DATABASE_ADMIN_URL` (usuario `mandale_admin`):
   - `ALTER DATABASE <POSTGRES_DB> SET timezone TO 'UTC'`;
   - aplica `db/sql/*.sql` en orden;
   - asigna las contraseñas de `mandale_app` y `mandale_lectura` desde `POSTGRES_APP_PASSWORD` y
     `POSTGRES_LECTURA_PASSWORD` (sin variable, el rol queda como esté).
4. **`python manage.py cargar_semilla`**: ejecuta `cargar_csv.py <SEMILLA_PATH>` (no duplica).
5. **Gunicorn.**

Si cualquier paso falla, el contenedor no arranca y el log dice qué archivo falló y por qué.

El usuario `mandale_app` lo crea `infra/postgres/init/01_usuario_app.sh` la primera vez que se crea
el volumen `pgdata` (con permiso para crear las tablas de Django en `public`).

## 2. Crear, cargar y verificar a mano

Desde `infra/` con el docker compose corriendo (las herramientas están dentro de la imagen de `app`):

```bash
docker compose exec app python db/herramientas/crear_bd.py
docker compose exec app python db/herramientas/cargar_csv.py /app/semilla
docker compose exec app python db/herramientas/verificar.py
docker compose exec db psql -U mandale_admin -d mandale -c '\dt mandale.*'
```

- **Semilla** (`ml/data/semilla/`, solo Valeria): 144 operaciones y 153 asientos; saldos 1.941,50 USD y
  1.629.400 ARS.
- **Set completo**: `python ml/generar_datos.py --modo completo` genera `ml/data/completo/`
  (301 usuarios, ~41 mil operaciones; carga en ~22 s). Para cargarlo, montar la carpeta y pasarla
  a `cargar_csv.py`.
- **Carga**: todo en una transacción. Si algo falla no queda nada cargado y se informa
  `archivo, línea N: motivo`. Las cuentas entran en 0 y el trigger acumula el saldo con los asientos
  en el orden del archivo (cronológico).

## 3. Pruebas

```bash
cd infra
docker compose --profile pruebas run --rm pruebas_db
```

El servicio `pruebas_db` no expone puertos ni toca la base real: crea bases temporales
`mandale_test_<aleatorio>` en el servicio `db`, aplica los scripts, carga la semilla y el set completo
(generado al vuelo, para los `EXPLAIN`) y las borra al terminar. ~35 s, 186 pruebas.

## 4. Integración con Django (tarea del backend)

**Conexión** (`backend/config/settings.py`): `DATABASE_URL` (usuario `mandale_app`) y
`"OPTIONS": {"options": "-c search_path=mandale,public"}`. Con eso los modelos usan `db_table = "operacion"`
sin prefijo y las tablas de Django siguen en `public`.

**Modelos**: borrador con `inspectdb` y ajuste a mano. `db/` no escribe modelos ni vistas de Django.

```bash
docker compose exec app python manage.py inspectdb usuario cuenta operacion asiento > /tmp/borrador.py
```

`inspectdb` ya genera `managed = False` y `db_table`. Ajustes necesarios (verificados con la base real):

| Qué | Por qué | Ajuste |
|---|---|---|
| `usuario.auth_user_id` sale como `IntegerField` | `inspectdb` no detecta la FK hacia `public.auth_user` | `OneToOneField(settings.AUTH_USER_MODEL, db_column="auth_user_id", null=True, on_delete=models.SET_NULL)` |
| `id`, `creado_en`, `actualizado_en`, `saldo`, `version`, `confiable`, `idioma`… | Django no conoce los valores por defecto de la base y enviaría `NULL` | `default=uuid.uuid4` en los UUID; `db_default=Now()` (Django 5) en fechas; `db_default=` en el resto, o dejar que los ponga la base |
| `asiento.saldo_resultante` obligatorio | Lo calcula el trigger; cualquier valor enviado se ignora | No crear asientos con el ORM: usar `fn_registrar_operacion` (abajo) |
| Valores cerrados (`tipo`, `estado`, `nivel`…) | Son `CHECK` en la base | `CharField(choices=...)` con `TextChoices`, mismos valores que `PLAN.md` §4 |
| Montos | `NUMERIC(20,6)` | `DecimalField(max_digits=20, decimal_places=6)`, nunca `float` |

**Registrar operaciones** (operación + asientos en una transacción, idempotente por `clave_idempotencia`):

```python
from psycopg.types.json import Jsonb   # o json.dumps con los montos como texto
cursor.execute("SELECT mandale.fn_registrar_operacion(%s, %s)", [
    Jsonb({"usuario_id": "...", "tipo": "envio", "estado": "completada", "monto_origen": "200.00", ...}),
    Jsonb([{"cuenta_id": "...", "monto": "-200.50"}]),     # §3.7 del modelo: envío = −(monto + comisión)
])
```

**Errores de la base** (el mensaje es el código del contrato §3):

| Mensaje | SQLSTATE | Cuándo |
|---|---|---|
| `saldo_insuficiente` | P0001 | el asiento dejaría la cuenta en negativo |
| `asiento_inmutable` | P0001 | se intentó editar o borrar un asiento |
| `clave_repetida_otros_datos` | 23505 | misma `clave_idempotencia` con otros datos |
| `cuenta_ajena` / `cuenta_inexistente` | 23514 / 23503 | asiento sobre una cuenta de otro usuario o inexistente |

**Consultas con nombre** (`consultas/consultas.sql`): `resumen_mes`, `movimientos`, `gasto_por_categoria`,
`por_destinatario`, `saldos`, `cobros_duplicados`, `perfil_envios`, `total_a_destinatario_24h`,
`destinatario_es_conocido`, `dispositivo_es_conocido`, `conversiones_a_usd`.

```python
import sys; sys.path.insert(0, "db/herramientas")
import consultas
cursor.execute(consultas.cargar()["resumen_mes"], {"usuario_id": uid, "mes": "2026-11-01"})
```

**Pendiente en el backend**: `cargar_semilla` debe crear el usuario de Django de Valeria con
`DEMO_PASSWORD` y llenar `mandale.usuario.auth_user_id` (ver `backend/PENDIENTES.md`).

## 5. Roles y permisos

| Rol | Puede | No puede |
|---|---|---|
| `mandale_admin` | todo (dueño; lo usan `crear_bd.py`, `cargar_csv.py`, `verificar.py` y los respaldos, vía `DATABASE_ADMIN_URL`) | — |
| `mandale_app` (Django) | `SELECT`, `INSERT`, `UPDATE` en tablas; leer vistas; ejecutar funciones | `DELETE` y `TRUNCATE` en cualquier tabla; `UPDATE` en `asiento`; crear o borrar objetos |
| `mandale_lectura` (análisis) | `SELECT` en las vistas `v_*` | leer tablas, escribir, ejecutar funciones; iniciar sesión sin `POSTGRES_LECTURA_PASSWORD` |

## 6. Respaldos

```bash
sh db/herramientas/respaldar.sh          # desde la raíz → respaldos/mandale-<fecha UTC>.dump
```

- `pg_dump -Fc` corre dentro del contenedor `db` con sus propias variables: ninguna contraseña pasa
  por el script. Si falla, no deja archivo.
- Incluye el esquema `mandale` y las tablas de Django (con hashes de contraseñas): guárdalo fuera del
  repositorio (`respaldos/` y `*.dump` están en `.gitignore`).
- **Restaurar** (reemplaza los objetos existentes):

  ```bash
  docker compose -f infra/docker-compose.yml exec -T db \
    sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < respaldos/<archivo>.dump
  ```

  Verificado restaurando en una base aparte: mismas operaciones, asientos, saldos, vistas, triggers y
  permisos que la original.
- En Lightsail, además, sacar un *snapshot* de la instancia antes de la demo (`infra/CONTENEDORES.md` §10).

### Reiniciar la demo (`docs/DECISIONES.md` D2)

No hay endpoint para reiniciar: los asientos no se editan ni se borran, así que la demo vuelve a cero
restaurando un respaldo tomado con la base recién cargada.

```bash
sh db/herramientas/reiniciar_demo.sh --guardar   # una vez → respaldos/semilla.dump
sh db/herramientas/reiniciar_demo.sh             # o: reiniciar_demo.sh <otro.dump>
```

1. Detiene `app` y `bot`.
2. `pg_restore --clean --if-exists --single-transaction` como administrador: si falla, la base queda como estaba.
3. Arranca `app` y `bot` (el arranque normal es repetible y no cambia los datos restaurados).
4. Imprime `verificar.py`.

Verificado (28-11-2026): tras un envío de 200 USD + 0,50 de comisión (USD 1.741,00, 145 operaciones), el
reinicio deja 1.941,50 USD, 1.629.400 ARS, 144 operaciones, 153 asientos, `verificar.py` 6 de 6, y los
permisos, triggers y vistas intactos.

## 7. Contenedores

- `db` (`postgres:16-alpine`): sin puertos expuestos, volumen `pgdata`. Consola SQL:
  `docker compose exec db psql -U mandale_admin -d mandale`.
- `app` copia `db/` en la imagen (`/app/db`): un cambio en `db/sql/` se aplica con
  `docker compose up -d --build app`.
- `docker compose down -v` **borra la base completa** (y la vuelve a crear vacía al siguiente arranque).
