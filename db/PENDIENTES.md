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

## Hito 2 (usuarios y cuentas)

- **`public.auth_user` en las pruebas:** `conftest.py` crea `public.auth_user (id SERIAL PRIMARY KEY)`
  en la base temporal antes de aplicar los scripts (no hay Django). En el contenedor `app` la crea
  `migrate`, que corre antes que `crear_bd.py`. Verificado: la FK `fk_usuario_auth_user` se crea
  aunque `auth_user` sea de `mandale_app`, porque `crear_bd.py` usa `mandale_admin` (superusuario).
- **`creado_en` / `actualizado_en`:** en `usuario`, `cuenta` y `destinatario` (las tablas que el
  Hito 4 actualiza con `fn_actualizado_en`). `dispositivo` ya tiene `primer_uso`/`ultimo_uso`;
  `preferencia` queda sin ellas. → Confirmar si `preferencia` las necesita (la PWA la edita con PATCH).
- **Valores por defecto** (no vienen en el modelo, pero no agregan columnas): `cuenta.saldo = 0`,
  `cuenta.version = 0` (los pide el plan), `dispositivo.confiable = false`,
  `preferencia.ocultar_montos_telegram = false` e `idioma = 'es'`.
- **`CHECK` agregados para integridad:** `huella_hash` e `identificador_hash` son SHA-256 en
  hexadecimal minúscula (64 caracteres), `dispositivo.ultimo_uso >= primer_uso`,
  `cuenta.version >= 0` y `preferencia.umbral_alerta_usd > 0`. Los CSV de la semilla y del set
  completo (`--modo completo`) cumplen todos los valores cerrados y los formatos de hash.
- **Claves foráneas sin `ON DELETE`** (salvo `auth_user_id`): no se puede borrar un usuario con
  cuentas, dispositivos, destinatarios o preferencia. Coherente con un libro mayor inmutable.

## Hito 3 (operaciones y libro mayor)

- **Índice de pausadas: el plan se contradice.** El Hito 3 dice `(estado, disponible_desde) WHERE
  estado = 'pausada'` y el ejemplo de §6 dice `(disponible_desde) WHERE estado = 'pausada'`. Se usó
  el del ejemplo: dentro del índice parcial `estado` es siempre `'pausada'`, así que incluirlo no
  aporta y ocupa espacio. → Corregir el plan si se acepta.
- **`ix_asiento_operacion (operacion_id)`:** se creó como pide el plan, aunque el
  `UNIQUE (operacion_id, cuenta_id)` ya empieza por `operacion_id` y sirve para las mismas búsquedas.
- **`saldo_resultante NOT NULL` sin valor por defecto:** hasta el Hito 4 hay que darlo al insertar;
  desde el Hito 4 lo calcula `fn_aplicar_asiento` (el CSV no lo trae).
- **`CHECK` agregados para integridad:** `monto_destino > 0`, `tasa_aplicada > 0`, una operación no
  puede ser su propio padre, `asiento.monto <> 0` y `asiento.saldo_resultante >= 0` (el trigger del
  Hito 4 da el error `saldo_insuficiente` antes de llegar a este `CHECK`).
- **Tipos de texto:** `VARCHAR` con los largos del modelo (`clave_idempotencia VARCHAR(64)`,
  `descripcion` y `mensaje VARCHAR(200)`), igual que en los hitos 1 y 2.
- Semilla y set completo revisados contra todas las reglas: 0 violaciones, sin claves de
  idempotencia ni pares (operación, cuenta) repetidos, padres antes que hijas.

## Hito 4 (funciones y triggers)

- **Errores para el backend:** el mensaje es el código del contrato (§3), así el backend lo puede
  traducir directo. `saldo_insuficiente` y `asiento_inmutable` (SQLSTATE P0001, como pide el plan);
  además `cuenta_inexistente` (23503), `cuenta_ajena` (23514) y `clave_repetida_otros_datos` (23505).
  El detalle de los errores lleva solo ids, **nunca montos** (regla de logs sin cifras).
- **Validación agregada en `fn_aplicar_asiento`:** el asiento solo puede mover cuentas del mismo
  usuario de la operación (`cuenta_ajena`). No estaba en el plan; evita errores del backend.
- **`saldo_resultante` lo calcula siempre el trigger:** si quien inserta envía un valor, se ignora.
- **`fn_registrar_operacion(p_operacion JSONB, p_asientos JSONB DEFAULT '[]')` → UUID:** firma
  propuesta (el plan solo decía "opcional pero recomendado"). Los montos van como texto en el JSON
  para no perder precisión. Los asientos sin `creado_en` toman la `fecha` de la operación.
  Idempotencia del contrato §1: misma clave y mismos datos esenciales (tipo, monto_origen,
  moneda_origen, destinatario_id, comercio_id) → devuelve el id existente sin duplicar; datos
  distintos → `clave_repetida_otros_datos`. → Confirmar con el backend la firma y los datos esenciales.
  Si dos llamadas con la misma clave llegan **a la vez**, la segunda falla con la `UniqueViolation`
  de `uq_operacion_idempotencia` (no devuelve el id): el backend debe reintentar una vez.
- **Conflicto con el contrato §10 (`POST /api/demo/reiniciar`):** "borra las operaciones creadas
  durante la demo", pero los asientos son inmutables (no se pueden borrar) y `mandale_app` no tendrá
  `DELETE` sobre `asiento` ni `operacion` (Hito 9). → Decidir: (a) reiniciar con asientos inversos
  (respeta el libro mayor, pero las operaciones quedan), o (b) un script de administración que corre
  como `mandale_admin` y desactiva el trigger solo durante el reinicio.
- **`TRUNCATE`** no dispara triggers de fila: la protección contra vaciar `asiento` queda a cargo de
  los permisos del Hito 9 (`mandale_app` sin `TRUNCATE`).
- **Pruebas de concurrencia:** con COMMIT real en conexiones separadas. Verifican que la segunda
  transacción **queda esperando el bloqueo** (`pg_stat_activity.wait_event_type = 'Lock'`) y luego
  recibe `saldo_insuficiente`, y que 10 gastos en paralelo no pierden ninguna actualización.
  Repetidas 5 veces sin fallas.

## Hito 5 (riesgo y canales)

- **Varias evaluaciones por operación:** el diagrama del modelo dice `OPERACION ||--o| EVALUACION_RIESGO`
  (cero o una), pero el contrato §7.4 recalcula el riesgo al responder el propósito y devuelve un
  `evaluacion_id` nuevo, y el modelo dice "una por cada intento de envío evaluado". Se permite más de
  una (sin `UNIQUE (operacion_id)`) con índice `(operacion_id, creado_en DESC)` para la última (§7.9).
  → Confirmar o corregir el diagrama.
- **`notificacion.tipo` como valor cerrado:** `envio_entregado`, `cobro_duplicado`, `pausa_lista`
  (los que lista el modelo). Si el bot o el backend necesitan otro, hay que agregarlo al modelo y al CHECK.
- **`token_vinculacion.creado_en`:** agregada (el modelo pide `creado_en` en tablas transaccionales y
  define `expira_en` como "creado + 10 min"). `CHECK (expira_en > creado_en)`.
- **`CHECK` agregados para integridad:** `probabilidad_modelo` entre 0 y 1; forma de los JSON
  (`reglas_cumplidas` y `senales_texto` listas, `perfil_snapshot` y `senales_comportamiento` objetos,
  `payload` objeto); `token_hash` SHA-256 hexadecimal; en `vinculo_telegram`, `activo` equivale a no
  tener `desvinculado_en`, y `desvinculado_en >= vinculado_en`; una notificación `enviada` lleva `enviada_en`.
- **Índices agregados** (búsquedas del contrato): `evaluacion_riesgo (operacion_id, creado_en DESC)`,
  `reporte_fraude (operacion_id)`, `token_vinculacion (usuario_id)`,
  `vinculo_telegram (usuario_id) WHERE activo` (estado §8.2 y X-Chat-Id → usuario) y
  `notificacion (usuario_id, creado_en DESC)`.
- **Un usuario puede tener más de un vínculo activo** (con chats distintos): el modelo no lo limita.
  → Confirmar si debe ser uno solo por persona.
- `reporte_fraude.csv` del set completo: 227 filas, todas `sintetico`, tipos válidos.

## Hito 6 (datos de referencia)

- **Valores copiados de `ml/data/semilla/{moneda,pais,categoria}.csv`** (iguales en el set completo),
  incluidos los nombres con tilde y los decimales. Una prueba compara la base con los CSV fila por
  fila, así que si el generador cambia un nombre, la prueba avisa.
- **Decimales:** el plan fija USD = 2 y USDT = 6; para el resto se tomó el CSV: `CLP` = 0 y las demás = 2.
- **`ON CONFLICT DO NOTHING`:** si alguien cambia un nombre a mano en la base, volver a ejecutar el
  script no lo pisa. Para corregir un valor de referencia hace falta un `UPDATE` explícito.
- **Pruebas de los hitos 1 a 5** que insertaban `USDT`/`ARS` ahora usan `ON CONFLICT DO NOTHING`
  (esos datos ya los inserta 080).
- **`pruebas_db` monta la semilla** en `/semilla` (solo lectura, `SEMILLA_PATH=/semilla`): la usan esta
  prueba y las del Hito 7.

## Hito 7 (carga de CSV)

- **Orden real de carga:** `moneda`, `pais`, `categoria` (también vienen en CSV; se insertan con
  `ON CONFLICT DO NOTHING` porque 080 ya las crea) y luego el orden del plan: `comercio`, `tasa_cambio`,
  `usuario`, `cuenta`, `dispositivo`, `destinatario`, `operacion`, `asiento`, `reporte_fraude`.
- **`ON CONFLICT` apunta a la clave de cada tabla** (`id`, `codigo` o la clave natural), no a cualquier
  conflicto: un correo repetido con otro `id`, por ejemplo, **sí** da error en vez de omitirse.
- **Asientos sin `ON CONFLICT` (importante):** el trigger `BEFORE INSERT` mueve el saldo *antes* de que
  PostgreSQL detecte el conflicto, así que un asiento repetido se descartaría pero dejaría el saldo
  sumado dos veces. Los asientos existentes se excluyen con `NOT EXISTS` antes de insertar. Una prueba
  carga la semilla dos veces y confirma que saldos y versiones no cambian.
- **Orden del archivo:** cada CSV pasa a una tabla temporal con un número de fila y se inserta
  `ORDER BY` ese número, así los asientos se aplican en orden cronológico.
- **`cuenta.saldo` y `cuenta.version` se cargan siempre en 0**, aunque el CSV traiga otro valor.
- **Errores con archivo, línea y motivo:** los de formato los informa `COPY` con su línea; los de
  restricciones y triggers se ubican repitiendo la inserción fila por fila (solo cuando algo falla).
  Todo en una transacción: si algo falla, no queda nada cargado. También se rechazan columnas que no
  existen en la tabla y archivos faltantes (se exigen los 12 CSV).
- **`verificar.py`** (plan §8) se adelantó a este hito porque es parte de la aceptación del Hito 7.
- **Prueba de volumen** (set completo, `--usuarios 300 --semilla 42`): 40.932 operaciones y 42.853
  asientos cargados en 21,9 s; segunda carga en 1,7 s sin filas nuevas; los 6 chequeos de
  `verificar.py` en OK y ninguna cuenta en negativo.
- **En `app`:** `cargar_semilla` ejecuta `cargar_csv.py` con `DATABASE_URL` (`mandale_admin`). Primer
  arranque: 144 operaciones y 153 asientos; reinicio: 0 nuevas. Saldos de Valeria: 1.941,50 USD y
  1.629.400 ARS.
- **Archivo de pruebas nuevo `tests/test_carga.py`** (no está en la estructura del plan §2): separa la
  mecánica de carga de las cifras de Valeria (`test_semilla_valeria.py`, que se completa en el Hito 8).
- **Pendiente del backend (no es de db/):** `cargar_semilla` todavía no crea el usuario de Django de
  Valeria con `DEMO_PASSWORD` ni llena `usuario.auth_user_id` (ver `backend/PENDIENTES.md`).

## Hito 8 (vistas y consultas)

- **Tasa vigente = la más reciente de la serie (confirmar).** La serie simulada de ARS llega a 1.400 el
  30-11-2026; con `vigente_desde <= now()` (hoy 28-11-2026) la tasa sería 1.387,33 y no darían los
  1.163,86 USD / 3.105,36 USD ni el +21,95 % del contrato. `v_tasa_vigente` toma la última fila de cada
  moneda, sin mirar la fecha actual, así las cifras no dependen del día en que se corran.
  → Con tasas reales (o si la serie se extiende al futuro) hay que agregar `WHERE vigente_desde <= now()`.
- **Meses y años en UTC** (`fecha AT TIME ZONE 'UTC'`), sin depender de la zona de la sesión: un ingreso
  del 30-11 a las 23:30 en Colombia cuenta en diciembre. El contrato dice que la zona de la persona la
  aplica el frontend solo al mostrar.
- **Movimientos (§5.3):** solo `completada` (la regla general del plan). `monto_usd` y `monto` con signo;
  envíos con comisión; conversiones como una fila en la moneda de destino y con signo positivo.
  → Si la PWA debe mostrar también envíos `pausada` o `pendiente`, se cambia el filtro de `v_movimiento`.
- **Alerta `cobro_duplicado` solo en el segundo cobro y siguientes** (el primero queda sin alerta), igual que
  el ejemplo del contrato. Suscripción del mismo comercio, mismo monto y moneda, mismo mes.
- **`v_perfil_envios` incluye a quien no ha enviado** (`n_envios = 0`, umbral 300, sin países) para que el
  motor de riesgo siempre reciba una fila. `percentile_cont` devuelve float8: se convierte a
  `NUMERIC(20,6)` con `round` (en la prueba, 650,000000 exacto).
- **`por_destinatario`** busca por id exacto o por el comienzo del nombre sin distinguir mayúsculas
  ("car" → Carlos y Carla); el backend decide si la respuesta es ambigua (contrato §5.5).
- **Columnas extra en las vistas** (no cambian tablas): `v_movimiento.moneda/monto/alerta`,
  `v_cobro_duplicado.comercio/moneda/operaciones`, `v_saldo.cuenta_id/tipo/tasa`: las pide el contrato.
- **`resumen_mes` devuelve siempre una fila** (en cero si el mes no tiene movimientos).
- **Cargador de consultas:** `herramientas/consultas.py` lee `consultas.sql` por nombre (lo pueden usar
  el backend y las pruebas).
- **Para el backend:** la serie mensual de tasas del rendimiento (`serie_tasa`, contrato §5.6) y el total
  `total_usd` no son consultas del plan; se calculan con `tasa_cambio` y con la suma de `saldos`.
- **EXPLAIN con el set completo** (41 mil operaciones, `ANALYZE` previo): `resumen_mes` usa
  `ix_operacion_usuario_fecha` (Bitmap Index Scan); `movimientos` usa `ix_operacion_usuario_fecha` (Index
  Scan + Limit) y la alerta usa `ix_operacion_usuario_tipo_fecha`. Ningún `Seq Scan` sobre `operacion`.
  La prueba genera el set completo al vuelo (`pruebas_db` monta `ml/generar_datos.py`): suma ~25 s.

## Hito 9 (roles y permisos)

- **`mandale_app` sin `DELETE` ni `TRUNCATE` en ninguna tabla** (el plan exige al menos `asiento` y
  `operacion`; el contrato no tiene endpoints que borren) y **sin `UPDATE` en `asiento`** (además del
  trigger). → Si el backend necesita borrar algo (p. ej. tokens vencidos), otorgarlo puntualmente.
- **`mandale_lectura`:** solo `SELECT` en las vistas `v_*`, sin `LOGIN` salvo que exista
  `POSTGRES_LECTURA_PASSWORD` (agregada a `.env.example`).
- **Contraseñas:** `crear_bd.py` hace `ALTER ROLE ... LOGIN PASSWORD` desde `POSTGRES_APP_PASSWORD` y
  `POSTGRES_LECTURA_PASSWORD` en cada arranque, así cambiar la clave de `mandale_app` en `.env` ya
  funciona sin recrear el volumen. Nunca se imprimen.
- **Nombres de rol fijos** (`mandale_app`, `mandale_lectura`), como en el plan: si se cambia
  `POSTGRES_APP_USER` en `.env`, hay que cambiar también `090_permisos.sql`.
- **090 quita y vuelve a dar todos los permisos en cada ejecución**, porque 070 recrea las vistas.
- Las pruebas usan `SET ROLE` (sin contraseñas) y un rol desechable para probar la asignación de claves.
- Verificado en `app`: Django conecta como `mandale_app`, lee `v_saldo` y `DELETE FROM asiento` se rechaza.

## Hito 10 (integración con Django y contenedores)

- `db/README.md` documenta el orden de arranque (`migrate` → `crear_bd.py` → `cargar_semilla` →
  Gunicorn), la integración con Django, roles, pruebas, respaldos y contenedores.
- **`respaldar.sh` corre en la máquina anfitriona** y ejecuta `pg_dump -Fc` dentro del contenedor `db`
  (la imagen de `app` no trae `pg_dump`), con las variables de ese contenedor: ninguna contraseña pasa
  por el script. Deja `respaldos/mandale-<fecha UTC>.dump` (en `.gitignore`). Probado: respaldo,
  restauración en una base aparte con resultados idénticos (operaciones, asientos, saldos, vistas,
  triggers y permisos) y borrado de esa base.
- **`inspectdb` verificado contra la base real** (ve el esquema `mandale` por el `search_path` y genera
  `managed = False`). Ajustes que el backend debe hacer a mano, documentados en el README:
  `auth_user_id` como `OneToOneField` a `AUTH_USER_MODEL` (no lo detecta), valores por defecto de la base
  (`db_default`), y crear asientos solo con `fn_registrar_operacion`.

## Hito 11 (ajustes por decisiones, docs/DECISIONES.md)

- **D4:** `uq_vinculo_usuario_activo` (único parcial `(usuario_id) WHERE activo`) reemplaza al índice no
  único `ix_vinculo_usuario`, que se borra con `DROP INDEX IF EXISTS` para que una base existente quede igual.
- **D7:** `preferencia.creado_en` y `actualizado_en` con `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` (en
  `020_cuentas.sql`) y el trigger `trg_preferencia_actualizado_en` (en `060_funciones.sql`). **Decisión:**
  `actualizado_en` lo pone el trigger, igual que en las otras tablas que se editan; el backend no necesita
  escribirlo en `PATCH /api/me/preferencias` (DECISIONES §4 lo pedía al backend: queda cubierto por la base).
- **D2:** `herramientas/reiniciar_demo.sh` (`--guardar` toma `respaldos/semilla.dump`; sin argumento lo
  restaura con `pg_restore --clean --if-exists --single-transaction`). **Prueba manual**, no en pytest: el
  contenedor `pruebas_db` no tiene `docker` ni `pg_restore` 16. Evidencia en `db/README.md` §6.
- **S1:** las herramientas leen `DATABASE_ADMIN_URL` (antes `DATABASE_URL`, que ahora es la de `mandale_app`).
  `crear_bd.py` toma el nombre de la base de la URL si falta `POSTGRES_DB`.
- `tests/test_decisiones.py`: 7 pruebas nuevas (vínculo activo por persona, desactivar y vincular en la
  misma transacción, columnas y trigger de `preferencia`, `crear_bd.py` repetible sobre el esquema anterior).
- **D1, D3, D5, D6, D8, D9:** sin cambios en `db/`: ya estaba así (`v_tasa_vigente` usa la última tasa;
  `v_movimiento` filtra `estado = 'completada'`; varias evaluaciones por operación; firma de
  `fn_registrar_operacion`; `CHECK` de `notificacion.tipo`; sin `DELETE` para `mandale_app`).

## Definición de terminado (db/PLAN.md §11)

- [x] Hitos 1 a 11 completos con `pytest` en verde (186 pruebas)
- [x] `crear_bd.py` crea todo desde cero y es idempotente
- [x] `cargar_csv.py` carga la semilla y `verificar.py` pasa (también con el set completo)
- [x] Las cifras de Valeria coinciden con los mockups (plan §9 y contrato §12)
- [x] Roles `mandale_app` y `mandale_lectura` funcionando
- [x] `db/README.md`: creación, carga, respaldos, reinicio, integración con Django y contenedores
- [x] `db/PENDIENTES.md` con decisiones abiertas

## Decisiones abiertas

Ninguna: las 8 que había (tasa vigente, reinicio de la demo, vínculos de Telegram, evaluaciones por
operación, fechas de `preferencia`, índice de pausadas, firma de `fn_registrar_operacion` y estados de
`v_movimiento`) quedaron **resueltas en [docs/DECISIONES.md](../docs/DECISIONES.md)** (D1 a D7) y aplicadas.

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

- **JSON.** Se usa `JSONB`; el modelo ya dice `JSONB` (DECISIONES D7).
- El generador solo usa la librería estándar de Python. Se corrigió la salida por consola en
  Windows (cp1252 no imprime `→`), sin cambiar los datos generados.

## M1 de docs/PLAN_MULTIMONEDA.md: movimientos en la moneda de origen (29-11-2026)

- `v_movimiento` (`070_vistas.sql`): en envíos, `monto` = suma de los asientos del envío sobre la cuenta de su
  `moneda_origen` (comisión incluida) y `moneda` = `moneda_origen`. `monto_usd` no cambia. Sin cambios en tablas ni
  columnas; la subconsulta usa `ix_asiento_operacion` (los `EXPLAIN` siguen sin `Seq Scan`).
- **Decisión:** si un envío completado no tiene asientos, se usa la regla anterior, `−(monto_origen + comision_usd)`.
  Con datos reales no pasa (`verificar.py`, chequeo 2), pero las pruebas arman envíos sin asientos y así no cambian.
- `tests/test_multimoneda.py` (5 pruebas):
  - un envío de 200000 ARS aparece con −200700 ARS (`monto_usd` −143.357143) y suma 142.857143 a `enviado` en
    `v_resumen_mensual`;
  - un envío desde USD sigue igual;
  - los envíos y el resumen de noviembre de la semilla no cambian.
- Suite: `db/` 194 en verde; backend 62 en verde; `verificar.py` 6 de 6.

## COP en pesos enteros (29-11-2026)

- **Decisión:** COP lleva 0 decimales, igual que CLP y que el backend (`apps/envios/dominio/paises.py`). Antes
  `mandale.moneda` tenía 2.
- `sql/080_datos_referencia.sql`: COP con 0 y un `UPDATE ... WHERE codigo = 'COP' AND decimales <> 0` (idempotente),
  porque `ON CONFLICT DO NOTHING` no corrige una base ya creada. También `ml/data/semilla/moneda.csv` y
  `ml/generar_datos.py` (los montos no cambian: el generador no redondea por moneda).
- Pruebas nuevas en `tests/test_esquema.py`: COP y CLP sin decimales; `crear_bd.py` corrige una base con COP = 2.
  Suite: 196 en verde.
- `respaldos/semilla.dump` (local, no versionado) tiene COP = 2. Al restaurarlo con `reiniciar_demo.sh`, el arranque
  de `app` corre `crear_bd.py` y lo deja en 0; conviene volver a tomarlo.
- **Diferencia previa, no tocada:** `ml/data/semilla/dispositivo.csv` no coincide con lo que genera
  `ml/generar_datos.py`: la `huella_hash` de Valeria cambió en el commit `a149f72` solo en el CSV. **Pregunta:**
  ¿se lleva ese hash al generador o la semilla vuelve a la del generador?
