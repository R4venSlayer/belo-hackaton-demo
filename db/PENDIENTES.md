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

## Implementación de los hitos 1–9 y del backend (28-11-2026)

Decisiones tomadas (revisar con el equipo):

- **`search_path` de Django = `public,mandale`** (no `mandale,public` como dice el plan §7). PostgreSQL crea los
  objetos en el primer esquema del `search_path` **que exista**, sin mirar permisos: con `mandale` primero,
  `migrate` falla con *permission denied for schema mandale* (probado). Con `public` primero, las tablas de
  Django quedan en `public` y `operacion`, `usuario`, etc. se resuelven en `mandale` porque los nombres no chocan.
- **Carga idempotente de asientos.** El trigger `fn_aplicar_asiento` corre *antes* de que PostgreSQL detecte el
  conflicto, así que `ON CONFLICT DO NOTHING` duplicaría el saldo en una recarga. `cargar_csv.py` filtra con
  `NOT EXISTS` antes de insertar (para todas las tablas, por coherencia).
- **Histórico, reemplazado por §12 del contrato.** La versión anterior de `v_tasa_vigente` filtraba `vigente_desde <= now()`**: `tasa_cambio.csv` trae tasas con fecha futura (hasta el
  30-11-2026) y sin el filtro la "tasa vigente" sería una del futuro.
- **`v_movimiento`**: las conversiones se muestran con `monto_usd` positivo si compran USD/USDT y negativo si
  los venden (el modelo no lo define).
- **`dispositivo` sin `creado_en`**: el modelo no lo lista (tiene `primer_uso`).
- **`fn_registrar_operacion`** (opcional) no se implementó: el backend usa `apps/operaciones/servicios.py`
  dentro de `transaction.atomic()`, como pide el modelo §5.
- **Diseño anterior, reemplazado por `usuario.auth_user_id`**: `auth_user.username = str(usuario.id)`; el correo y la contraseña viven solo
  en `auth_user` (el modelo no los tiene). Los accesos de la semilla usan `<nombre>@demo.mandale.app`.
- **Tasas en vivo**: el backend guarda en `tasa_cambio` las de CriptoYa (`fuente = criptoya`, USDT) o
  ExchangeRate-API (`exchangerate-api`), como mucho una cada 10 minutos por moneda.
- **Reglas `reglas-v1`** (`backend/apps/riesgo/reglas.py`). El modelo solo menciona R2 (destinatario nuevo por
  `fecha_alta`), R8 (fraccionamiento en 24 h) y R11 (XGBoost). Propuesta: R1 monto > umbral del perfil,
  R2 destinatario nuevo, R3 país nuevo, R4 dispositivo nuevo, R5 cuenta pegada o cambios de pestaña,
  R6 patrón de estafa en el texto, R7 urgencia o secreto, R8 fraccionamiento, R9 nombre ≠ titular,
  R10 señal de la IA, R11 modelo. → **Confirmar con el equipo de datos.**
- **Pregunta del riesgo medio** = `evaluacion_riesgo.proposito`. Si la respuesta es `inversion` o
  `pedido_por_mensaje`, el envío pasa a `pausada` con `disponible_desde`.
- **Fuera del modelo (no son tablas)**: la consulta de titularidad sandbox (`backend/apps/proveedor/sandbox/
  titulares.csv`) y el estado de las redes (variable `REDES_ESTADO`) representan servicios externos.

Abierto:

- El flujo de envío parcial se implementa en §7.7 del contrato.
- `operacion` no tiene un campo de referencia del proveedor; el comprobante es `operacion.id`.

## Integración del contrato

La vista de tasa vigente selecciona la última tasa de cada moneda según el plan. En volúmenes anteriores, el esquema agrega el correo y la referencia a auth_user sin volver a cargar el libro mayor. El comando de semilla migra el acceso anterior de Valeria al correo del contrato.

La función reiniciar_demo limita el borrado a las operaciones de Valeria posteriores a la semilla. Reconoce las operaciones originales por la clave que asigna el generador a su propio UUID y recompone los saldos desde los asientos conservados. El bloqueo de tablas y la suspensión del trigger de inmutabilidad ocurren dentro de la misma transacción. El rol de la aplicación sigue sin permiso DELETE sobre el libro mayor.
