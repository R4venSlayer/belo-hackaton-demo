-- consultas.sql: consultas con nombre para el backend (db/PLAN.md, Hito 8).
-- Formato: cada consulta empieza con "-- name: <nombre>" y usa parámetros %(nombre)s (psycopg).
-- Se leen con db/herramientas/consultas.py:  consultas.cargar()["resumen_mes"]
-- Todas filtran por usuario_id: nunca devuelven datos de otra persona.
-- Fechas: "mes" es el primer día del mes (date, '2026-11-01'); "desde" es un timestamptz.


-- name: resumen_mes
-- Contrato §5.2. Siempre devuelve una fila (en cero si el mes no tiene movimientos).
SELECT %(mes)s::date AS mes,
       COALESCE(r.recibido, 0) AS recibido,  COALESCE(r.n_recibidos, 0) AS n_recibidos,
       COALESCE(r.enviado, 0)  AS enviado,   COALESCE(r.n_envios, 0)    AS n_envios,
       COALESCE(r.gastado, 0)  AS gastado,   COALESCE(r.n_gastos, 0)    AS n_gastos,
       COALESCE(r.comisiones, 0) AS comisiones
FROM (SELECT 1) AS una_fila
LEFT JOIN mandale.v_resumen_mensual r
       ON r.usuario_id = %(usuario_id)s AND r.mes = %(mes)s::date;


-- name: movimientos
-- Contrato §5.3. Más reciente primero. categoria opcional (NULL = todas).
SELECT id, fecha, tipo, estado, categoria, descripcion, contraparte, monto_usd, moneda, monto, alerta
FROM mandale.v_movimiento
WHERE usuario_id = %(usuario_id)s
  AND (%(categoria)s::text IS NULL OR categoria = %(categoria)s::text)
ORDER BY fecha DESC, id DESC
LIMIT %(limite)s;


-- name: gasto_por_categoria
-- Contrato §5.4. Envíos (sin comisión) y gastos del mes, de mayor a menor.
SELECT categoria, total
FROM mandale.v_gasto_por_categoria
WHERE usuario_id = %(usuario_id)s AND mes = %(mes)s::date
ORDER BY total DESC, categoria;


-- name: por_destinatario
-- Contrato §5.5. destinatario opcional: id exacto, o nombre sin distinguir mayúsculas
-- (coincidencia por el comienzo: "car" encuentra "Carlos" y "Carla"; el backend decide si es ambiguo).
SELECT destinatario_id, nombre, total, n_envios, comisiones
FROM mandale.v_por_destinatario
WHERE usuario_id = %(usuario_id)s AND anio = %(anio)s
  AND (%(destinatario)s::text IS NULL
       OR destinatario_id::text = %(destinatario)s::text
       OR lower(nombre) LIKE lower(%(destinatario)s::text) || '%%')
ORDER BY total DESC, nombre;


-- name: saldos
-- Contrato §5.1. total_usd = suma de saldo_usd (lo calcula el backend o la consulta total_saldo_usd).
SELECT moneda, tipo, saldo, tasa, saldo_usd
FROM mandale.v_saldo
WHERE usuario_id = %(usuario_id)s
ORDER BY moneda = 'USD' DESC, moneda, tipo;


-- name: cobros_duplicados
-- Contrato §5.7. Suscripciones cobradas más de una vez en el mes.
SELECT comercio_id, comercio, mes, monto, moneda, veces, operaciones
FROM mandale.v_cobro_duplicado
WHERE usuario_id = %(usuario_id)s AND mes = %(mes)s::date
ORDER BY comercio;


-- name: perfil_envios
-- Perfil de riesgo: n_envios, promedio_usd, umbral_p95 (300 si hay menos de 5 envíos), paises_conocidos.
SELECT n_envios, promedio_usd, umbral_p95, paises_conocidos
FROM mandale.v_perfil_envios
WHERE usuario_id = %(usuario_id)s;


-- name: total_a_destinatario_24h
-- Regla R8 (fraccionamiento): incluye envíos pendientes y pausados, no solo completados.
SELECT COALESCE(SUM(monto_usd), 0) AS total
FROM mandale.operacion
WHERE usuario_id = %(usuario_id)s
  AND destinatario_id = %(destinatario_id)s
  AND tipo = 'envio'
  AND estado IN ('completada', 'pausada', 'pendiente')
  AND fecha >= now() - interval '24 hours';


-- name: destinatario_es_conocido
-- Conocido = tiene al menos un envío completado (contrato §6). Devuelve también la fecha de alta (R2).
SELECT d.fecha_alta,
       EXISTS (SELECT 1 FROM mandale.operacion o
               WHERE o.usuario_id = d.usuario_id AND o.destinatario_id = d.id
                 AND o.tipo = 'envio' AND o.estado = 'completada') AS conocido
FROM mandale.destinatario d
WHERE d.usuario_id = %(usuario_id)s AND d.id = %(destinatario_id)s;


-- name: dispositivo_es_conocido
-- huella_hash = SHA-256 del identificador del navegador (encabezado X-Dispositivo). Sin filas = nuevo.
SELECT id, confiable, primer_uso, ultimo_uso
FROM mandale.dispositivo
WHERE usuario_id = %(usuario_id)s AND huella_hash = %(huella_hash)s;


-- name: conversiones_a_usd
-- Rendimiento (contrato §5.6): dólares guardados y pesos usados en conversiones a USD desde una fecha.
SELECT COALESCE(sum(monto_destino), 0) AS guardado_usd,
       COALESCE(sum(monto_origen), 0)  AS pesos_usados,
       count(*)                        AS n_conversiones,
       min(moneda_origen)              AS moneda_local
FROM mandale.operacion
WHERE usuario_id = %(usuario_id)s
  AND tipo = 'conversion' AND estado = 'completada'
  AND moneda_destino = 'USD'
  AND fecha >= %(desde)s;
