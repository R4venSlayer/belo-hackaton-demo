-- Consultas con nombre y parámetros %(nombre)s (estilo psycopg y Django).
-- El backend las carga por nombre (backend/apps/referencia/consultas.py). Fechas en UTC.

-- name: resumen_mes
SELECT recibido, n_recibidos, enviado, n_envios, gastado, n_gastos, comisiones
FROM mandale.v_resumen_mensual
WHERE usuario_id = %(usuario_id)s AND mes = %(mes)s::date;

-- name: movimientos
-- Contrato §5.3. Paginación por cursor (fecha, id): el cursor es la última fila de la página anterior.
SELECT m.id, m.fecha, m.tipo, m.estado, m.categoria, m.descripcion, m.contraparte, m.monto_usd, m.moneda, m.monto,
       m.es_suscripcion,
       (m.tipo = 'gasto' AND EXISTS (
           SELECT 1 FROM mandale.v_cobro_duplicado d
           WHERE d.usuario_id = m.usuario_id AND d.comercio_id = m.comercio_id AND d.monto = -m.monto
             AND d.mes = date_trunc('month', m.fecha AT TIME ZONE 'UTC')::date)) AS cobro_duplicado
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

-- name: gasto_por_categoria
SELECT categoria, total
FROM mandale.v_gasto_por_categoria
WHERE usuario_id = %(usuario_id)s AND mes = %(mes)s::date
ORDER BY total DESC;

-- name: por_destinatario
SELECT destinatario_id, nombre, total, n_envios, comisiones
FROM mandale.v_por_destinatario
WHERE usuario_id = %(usuario_id)s AND anio = %(anio)s
ORDER BY total DESC;

-- name: saldos
SELECT moneda, tipo, saldo, saldo_usd
FROM mandale.v_saldo
WHERE usuario_id = %(usuario_id)s
ORDER BY (moneda = 'USD') DESC, moneda, tipo;

-- name: cobros_duplicados
SELECT d.comercio_id, c.nombre, d.monto, d.moneda, d.veces
FROM mandale.v_cobro_duplicado d
JOIN mandale.comercio c ON c.id = d.comercio_id
WHERE d.usuario_id = %(usuario_id)s AND d.mes = %(mes)s::date;

-- name: tasa_vigente
SELECT moneda, unidades_por_usd, vigente_desde, fuente
FROM mandale.v_tasa_vigente
WHERE moneda = %(moneda)s;

-- name: perfil_envios
SELECT n_envios, promedio_usd, umbral_p95, paises_conocidos
FROM mandale.v_perfil_envios
WHERE usuario_id = %(usuario_id)s;

-- name: total_a_destinatario_24h
-- Regla R8: lo enviado (o en curso) al mismo destinatario en las últimas 24 h.
SELECT COALESCE(SUM(monto_usd), 0) AS total
FROM mandale.operacion
WHERE usuario_id = %(usuario_id)s
  AND destinatario_id = %(destinatario_id)s
  AND tipo = 'envio'
  AND estado IN ('completada', 'pausada', 'pendiente')
  AND fecha >= now() - interval '24 hours';

-- name: destinatario_es_conocido
-- Conocido = ya recibió al menos un envío completado de esta persona.
SELECT EXISTS (
    SELECT 1 FROM mandale.operacion
    WHERE usuario_id = %(usuario_id)s AND destinatario_id = %(destinatario_id)s
      AND tipo = 'envio' AND estado = 'completada'
) AS conocido;

-- name: dispositivo_es_conocido
SELECT EXISTS (
    SELECT 1 FROM mandale.dispositivo
    WHERE usuario_id = %(usuario_id)s AND huella_hash = %(huella_hash)s AND confiable
) AS conocido;

-- name: conversiones_a_usd
SELECT COALESCE(SUM(monto_destino), 0) AS guardado_usd,
       COALESCE(SUM(monto_origen), 0)  AS pagado_origen,
       MIN(fecha)                      AS desde
FROM mandale.operacion
WHERE usuario_id = %(usuario_id)s
  AND tipo = 'conversion' AND estado = 'completada'
  AND moneda_destino IN ('USD', 'USDT')
  AND moneda_origen = %(moneda_origen)s
  AND fecha >= %(desde)s;
