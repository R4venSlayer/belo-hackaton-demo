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

-- ---------------------------------------------------------------------------
-- Consultas que usa el backend (apps/gestion, apps/envios). Solo lectura sobre las vistas.
-- ---------------------------------------------------------------------------

-- name: movimientos_pagina
-- Backend (contrato §5.3 completo): filtros tipo/desde/hasta y cursor (fecha, id), el cursor es la última fila de
-- la página anterior. La consulta "movimientos" de arriba queda como la versión simple que usan las pruebas de db/.
SELECT m.id, m.fecha, m.tipo, m.estado, m.categoria, m.descripcion, m.contraparte, m.contraparte_id,
       m.monto_usd, m.moneda, m.monto, m.monto_destino, m.moneda_destino, m.ruta, m.operacion_padre_id, m.alerta
FROM mandale.v_movimiento m
WHERE m.usuario_id = %(usuario_id)s
  AND m.estado = 'completada'
  AND (%(categoria)s::text IS NULL OR m.categoria = %(categoria)s::text)
  AND (%(tipo)s::text IS NULL OR m.tipo = %(tipo)s::text)
  AND (%(desde)s::timestamptz IS NULL OR m.fecha >= %(desde)s::timestamptz)
  AND (%(hasta)s::timestamptz IS NULL OR m.fecha < %(hasta)s::timestamptz)
  AND (%(cursor_fecha)s::timestamptz IS NULL OR (m.fecha, m.id) < (%(cursor_fecha)s::timestamptz, %(cursor_id)s::uuid))
ORDER BY m.fecha DESC, m.id DESC
LIMIT %(limite)s;

-- name: alertas_cobro_duplicado
-- Contrato §5.7: suscripciones cobradas más de una vez el mismo mes, con sus operaciones.
SELECT d.mes, c.nombre AS comercio, d.monto, d.moneda, d.veces,
       ARRAY(SELECT o.id FROM mandale.operacion o
             WHERE o.usuario_id = d.usuario_id AND o.comercio_id = d.comercio_id AND o.tipo = 'gasto'
               AND o.estado = 'completada' AND o.monto_origen = d.monto
               AND date_trunc('month', o.fecha AT TIME ZONE 'UTC')::date = d.mes
             ORDER BY o.fecha) AS operaciones
FROM mandale.v_cobro_duplicado d
JOIN mandale.comercio c ON c.id = d.comercio_id
WHERE d.usuario_id = %(usuario_id)s
ORDER BY d.mes DESC, c.nombre;

-- name: serie_tasa
-- Tasa de cierre por mes (la última del mes) desde una fecha, para el gráfico de rendimiento.
SELECT to_char(date_trunc('month', vigente_desde AT TIME ZONE 'UTC'), 'YYYY-MM') AS mes,
       (array_agg(unidades_por_usd ORDER BY vigente_desde DESC))[1] AS tasa
FROM mandale.tasa_cambio
WHERE moneda = %(moneda)s AND vigente_desde >= %(desde)s::timestamptz
GROUP BY 1
ORDER BY 1;

-- name: tasa_vigente
-- Misma regla que v_tasa_vigente (docs/DECISIONES.md D1: la última de la serie), con la fuente para la cotización.
SELECT moneda, unidades_por_usd, vigente_desde, fuente
FROM mandale.tasa_cambio
WHERE moneda = %(moneda)s
ORDER BY vigente_desde DESC
LIMIT 1;

-- name: conversiones_a_usd_por_moneda
-- Rendimiento (contrato §5.6) por moneda de origen, con la fecha de la primera conversión.
SELECT COALESCE(SUM(monto_destino), 0) AS guardado_usd,
       COALESCE(SUM(monto_origen), 0)  AS pagado_origen,
       MIN(fecha)                      AS desde
FROM mandale.operacion
WHERE usuario_id = %(usuario_id)s
  AND tipo = 'conversion' AND estado = 'completada'
  AND moneda_destino IN ('USD', 'USDT')
  AND moneda_origen = %(moneda_origen)s
  AND fecha >= %(desde)s;


-- name: ultimo_mes_con_movimientos
-- Mes por defecto de resumen y gasto por categoría (backend/PLAN.md, A2): primer día del mes, en UTC, de la
-- operación completada más reciente de la persona. Sin operaciones completadas: NULL. Usa ix_operacion_usuario_fecha.
SELECT date_trunc('month', MAX(fecha) AT TIME ZONE 'UTC')::date AS mes
FROM mandale.operacion
WHERE usuario_id = %(usuario_id)s AND estado = 'completada';
