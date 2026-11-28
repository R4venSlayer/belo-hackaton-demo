# Pendientes y decisiones – base de datos

## Decisiones tomadas al configurar Docker con PostgreSQL (antes del Hito 1)

- **Usuario `mandale_app` creado por infraestructura.** `infra/postgres/init/01_usuario_app.sh`
  lo crea la primera vez que arranca el volumen `pgdata`, con `CONNECT` sobre la base y
  `USAGE, CREATE` sobre `public` (desde PostgreSQL 15 no viene por defecto y `migrate` lo necesita).
  También fija `timezone = 'UTC'` en la base.
  → **Hito 9:** `090_permisos.sql` y `crear_bd.py` deben tolerar que el rol ya exista
  (`CREATE ROLE` condicional y `ALTER ROLE ... PASSWORD` para la contraseña) y dar los
  permisos sobre el esquema `mandale`.
- **Tablas de Django en `public` con dueño `mandale_app`.** Las crea `migrate` con ese usuario.
- **`entrypoint.sh` omite los pasos que aún no existen.** Si no hay `db/herramientas/crear_bd.py`,
  no aplica el esquema; si no hay `db/herramientas/cargar_csv.py`, `cargar_semilla` no carga nada.
  Al terminar los hitos 1 y 7 se ejecutan solos, sin tocar el backend.
- **Cómo llama Django al cargador.** `cargar_semilla` ejecuta
  `python db/herramientas/cargar_csv.py <SEMILLA_PATH>` con el `DATABASE_URL` del entorno
  (usuario `mandale_admin`). Un código de salida distinto de 0 detiene el arranque de `app`.
  → **Hito 7:** respetar esa firma (carpeta como único argumento).
- **El contenedor `app` corre como usuario sin privilegios** y copia `db/` en `/app/db`.
  Las rutas de los scripts deben ser relativas a la ubicación de cada script, no al directorio actual.

## Diferencias entre docs/modelo_datos.md y db/PLAN.md (gana el modelo, salvo que se decida otra cosa)

1. **Largo de `moneda.codigo`.** El modelo dice `CHAR(3)`, pero `USDT` tiene 4 letras y el plan
   (§6) usa `CHAR(4)`/`VARCHAR(4)`. Con `CHAR(3)` no cabe `USDT`. **Propuesta:** `VARCHAR(4)` en
   `moneda.codigo` y en todas sus FK (`pais.moneda_local`, `cuenta.moneda`, `operacion.moneda_*`...).
   → Corregir el modelo.
2. **Categoría `conversiones`.** El plan (Hito 6) pide 7 categorías incluida `conversiones`; el
   modelo lista 6 (sin `conversiones`). → Confirmar si se agrega al modelo.
3. **`notificacion`.** El modelo la marca "Futuro, opcional en MVP"; el plan (Hito 5) la crea.
   → Confirmar si entra en el MVP.
4. **`tasa_cambio`.** El modelo pide además `UNIQUE (moneda, vigente_desde)`; el plan solo el índice.
   Se implementa también el único.
5. **JSON.** El modelo dice `JSON`; el plan `JSONB`. Se usa `JSONB` (el propio modelo §5 lo admite).

## Diferencias entre ml/generar_datos.py y docs/modelo_datos.md §6 (bloquean el Hito 7)

El generador actual sirve para entrenar el modelo de riesgo, pero **no produce los CSV que carga
la base**:

| Tema | Generador hoy | Modelo §6 |
|---|---|---|
| Archivos | `usuarios`, `destinatarios`, `transacciones`, `mensajes`, `features` | 12 CSV por tabla: `pais`, `moneda`, `categoria`, `comercio`, `tasa_cambio`, `usuario`, `cuenta`, `dispositivo`, `destinatario`, `operacion`, `asiento`, `reporte_fraude` |
| Identificadores | `U0001`, `D00001`, `T000001`, `DEV-0001-A` | UUID |
| Etiqueta de fraude | columnas `es_estafa`/`tipo_estafa` en la transacción | tabla `reporte_fraude` aparte (`origen = sintetico`) |
| `destinatario.relacion` | `mamá`, `papá`, `primo`, `arrendador`, `proveedor`, `desconocido`... | `familia`, `amigo`, `trabajo`, `otro` (falta tabla de equivalencias) |
| Destinatario | sin `moneda`, `metodo`, `identificador_*`, `estado` | obligatorios |
| Operaciones | solo `ingreso` y `envio`, sin `estado`, `comision_usd`, `clave_idempotencia` | también `gasto`, `recarga`, `conversion`, comercios y asientos |
| Saldos | `saldo_antes_usd`/`saldo_despues_usd` en la transacción | `cuenta` + `asiento` (el trigger acumula el saldo) |
| Dispositivo | texto plano | `huella_hash` SHA-256 |
| Set mínimo de Valeria | no existe | debe reproducir las cifras de los mockups (plan §9) |
| Fechas | sin zona horaria | `TIMESTAMPTZ` en UTC |

Generar datos está **fuera del alcance** de `db/PLAN.md` (§10): hay que pedírselo al equipo de
datos (exportador a los 12 CSV + semilla de Valeria). Mientras tanto, el Hito 7 solo puede probarse
con CSV de ejemplo hechos a mano, y `test_semilla_valeria.py` queda en `skip`.

## Abierto

- `ml/data/semilla/` está vacía hasta que exista el exportador.
- El generador necesita `pandas`, `numpy` y `faker` (no hay `ml/requirements.txt` todavía).
