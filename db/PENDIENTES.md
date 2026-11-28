# Pendientes de db/

Decisiones abiertas y diferencias con docs/modelo_datos.md.

## Decisiones tomadas al configurar Docker con PostgreSQL (antes del Hito 1)

- **Usuario `mandale_app` creado por infraestructura.** `infra/postgres/init/01_usuario_app.sh`
  lo crea la primera vez que arranca el volumen `pgdata`, con `CONNECT` sobre la base y
  `USAGE, CREATE` sobre `public` (desde PostgreSQL 15 no viene por defecto y `migrate` lo necesita).
  También fija `timezone = 'UTC'` en la base.
  → **Hito 9:** `090_permisos.sql` y `crear_bd.py` deben tolerar que el rol ya exista
  (`CREATE ROLE` condicional y `ALTER ROLE ... PASSWORD` para la contraseña) y dar los
  permisos sobre el esquema `mandale`.
- **Tablas de Django en `public` con dueño `mandale_app`.** Las crea `migrate` con ese usuario.
- **Orden de arranque de `app`:** `migrate` → `crear_bd.py` → `cargar_semilla` (Hito 10 actualizado:
  `mandale.usuario.auth_user_id` referencia `public.auth_user`, que crea `migrate`).
  `crear_bd.py` corre con `DATABASE_URL` (`mandale_admin`, superusuario de la imagen oficial), así que
  puede crear la FK hacia `public.auth_user` aunque esa tabla sea de `mandale_app`.
- **`entrypoint.sh` omite los pasos que aún no existen.** Si no hay `db/herramientas/crear_bd.py`,
  no aplica el esquema; si no hay `db/herramientas/cargar_csv.py`, `cargar_semilla` no carga nada.
  Al terminar los hitos 1 y 7 se ejecutan solos, sin tocar el backend.
- **Cómo llama Django al cargador.** `cargar_semilla` ejecuta
  `python db/herramientas/cargar_csv.py <SEMILLA_PATH>` con el `DATABASE_URL` del entorno
  (usuario `mandale_admin`). Un código de salida distinto de 0 detiene el arranque de `app`.
  → **Hito 7:** respetar esa firma (carpeta como único argumento).
- **El contenedor `app` corre como usuario sin privilegios** y copia `db/` en `/app/db`.
  Las rutas de los scripts deben ser relativas a la ubicación de cada script, no al directorio actual.

## Hito 1 (base y referencia)

- **Corrección al plan §3 (`000_base.sql`):** PostgreSQL no acepta `ALTER DATABASE CURRENT ...`.
  La zona horaria la fija `crear_bd.py` con `ALTER DATABASE <POSTGRES_DB> SET timezone TO 'UTC'`
  (nombre leído de la variable de entorno), fuera de los scripts numerados. Además, cada conexión
  de las herramientas hace `SET TIME ZONE 'UTC'`. `000_base.sql` solo crea el esquema.
- **Tipos de texto:** `VARCHAR(n)` con los largos de `docs/modelo_datos.md` (el modelo gana sobre
  el `TEXT` + `CHECK (length)` del plan §3; son equivalentes).
- **Orden en `010_referencia.sql`:** moneda → pais → categoria → comercio → tasa_cambio (FK).
- **`CHECK` agregados para integridad** (sin columnas nuevas): `moneda.codigo` de 3 o 4 letras
  mayúsculas, `moneda.decimales` entre 0 y 6, `pais.codigo` de 2 letras mayúsculas,
  `categoria.codigo` en minúsculas y `_`, `tasa_cambio.unidades_por_usd > 0`.
- **Índice `tasa_cambio (moneda, vigente_desde DESC)`:** se creó como pide el plan, aunque el
  `UNIQUE (moneda, vigente_desde)` ya genera un índice que PostgreSQL puede recorrer al revés.
  Se puede quitar si se quiere ahorrar espacio.
- **Pruebas:** servicio `pruebas_db` del docker compose (perfil `pruebas`, sin puertos, `db/` en solo
  lectura): `docker compose --profile pruebas run --rm pruebas_db` desde `infra/`.
  `conftest.py` crea `mandale_test_<aleatorio>` con `DATABASE_URL` y la borra al terminar.
  Dependencias en `db/requirements-dev.txt`.

## Indicaciones para hitos siguientes

- **Hito 2:** `usuario.auth_user_id` referencia `public.auth_user` (Django migra antes que estos
  scripts). En las pruebas, si `public.auth_user` no existe, crear una tabla mínima
  `public.auth_user (id SERIAL PRIMARY KEY)`.
- **Hito 7:** `pais`, `moneda` y `categoria` también vienen en CSV: cargarlas con
  `ON CONFLICT DO NOTHING`, porque `080_datos_referencia.sql` ya las inserta.

## Resuelto en docs/modelo_datos.md y db/PLAN.md (versión del 28-11-2026)

- `moneda.codigo` y todas sus referencias son `VARCHAR(4)` (admite `USDT`).
- La categoría `conversiones` está en el modelo (7 categorías, igual que el Hito 6).
- `notificacion` es MVP (la usan los avisos del bot) → se crea en el Hito 5.
- `asiento` lleva `UNIQUE (operacion_id, cuenta_id)`; `tasa_cambio` lleva `UNIQUE (moneda, vigente_desde)`.
- `tasa_cambio.csv` y `asiento.csv` no traen `id`; la carga idempotente usa esas claves naturales.
- `asiento.csv` no trae `saldo_resultante` (lo calcula el trigger) y viene en orden cronológico.
- Semántica de montos y asientos por tipo de operación: `docs/modelo_datos.md` §3.7.
- Cifras de Valeria actualizadas en el plan §9: saldos **1.941,50 USD** y **1.629.400 ARS**.
- `ml/generar_datos.py` (v2) exporta los 12 CSV con UUID, `reporte_fraude` aparte y las cifras de
  Valeria verificadas. La semilla ya está en `ml/data/semilla/`; el set completo se regenera con
  `python ml/generar_datos.py --modo ambos` (`ml/data/completo/` no se versiona).

## Notas

- **JSON.** El modelo dice `JSON`; el plan `JSONB`. Se usa `JSONB` (el propio modelo §5 lo admite).
- El generador solo usa la librería estándar de Python. Se corrigió la salida por consola en
  Windows (cp1252 no imprime `→`), sin cambiar los datos generados.
