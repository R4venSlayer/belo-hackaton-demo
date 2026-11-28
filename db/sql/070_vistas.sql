-- Vistas para pantallas y riesgo (Hito 8). Los agregados solo cuentan operaciones completadas.
-- Los meses y años se calculan en UTC.
BEGIN;
SET search_path = mandale, public;

-- Movimientos con monto en USD con signo, como impacta en el saldo (§3.7).
-- Las conversiones son entre cuentas propias: se muestran con el monto en USD, positivo si
-- compran dólares (USD/USDT) y negativo si los venden.
CREATE OR REPLACE VIEW v_movimiento AS
SELECT o.id,
       o.usuario_id,
       o.fecha,
       o.tipo,
       o.estado,
       o.categoria,
       o.descripcion,
       COALESCE(d.nombre, c.nombre) AS contraparte,
       CASE o.tipo
           WHEN 'ingreso'    THEN o.monto_usd
           WHEN 'recarga'    THEN o.monto_usd
           WHEN 'envio'      THEN -(o.monto_usd + o.comision_usd)
           WHEN 'gasto'      THEN -o.monto_usd
           WHEN 'conversion' THEN CASE WHEN o.moneda_destino IN ('USD', 'USDT') THEN o.monto_usd ELSE -o.monto_usd END
       END AS monto_usd,
       o.comision_usd,
       o.destinatario_id,
       o.comercio_id,
       COALESCE(c.es_suscripcion, false) AS es_suscripcion,
       -- Monto con signo en la moneda de la cuenta afectada (contrato §5.3). Conversión: moneda de destino.
       CASE WHEN o.tipo = 'conversion' THEN o.moneda_destino ELSE o.moneda_origen END AS moneda,
       CASE o.tipo
           WHEN 'ingreso'    THEN o.monto_origen
           WHEN 'recarga'    THEN o.monto_origen
           WHEN 'envio'      THEN -(o.monto_origen + o.comision_usd)
           WHEN 'gasto'      THEN -o.monto_origen
           WHEN 'conversion' THEN o.monto_destino
       END AS monto
FROM operacion o
LEFT JOIN destinatario d ON d.id = o.destinatario_id
LEFT JOIN comercio c ON c.id = o.comercio_id;

CREATE OR REPLACE VIEW v_resumen_mensual AS
SELECT usuario_id,
       date_trunc('month', fecha AT TIME ZONE 'UTC')::date AS mes,
       COALESCE(SUM(monto_usd) FILTER (WHERE tipo = 'ingreso'), 0) AS recibido,
       COUNT(*) FILTER (WHERE tipo = 'ingreso')                    AS n_recibidos,
       COALESCE(SUM(monto_usd) FILTER (WHERE tipo = 'envio'), 0)   AS enviado,
       COUNT(*) FILTER (WHERE tipo = 'envio')                      AS n_envios,
       COALESCE(SUM(monto_usd) FILTER (WHERE tipo = 'gasto'), 0)   AS gastado,
       COUNT(*) FILTER (WHERE tipo = 'gasto')                      AS n_gastos,
       COALESCE(SUM(comision_usd), 0)                              AS comisiones
FROM operacion
WHERE estado = 'completada'
GROUP BY usuario_id, date_trunc('month', fecha AT TIME ZONE 'UTC')::date;

CREATE OR REPLACE VIEW v_gasto_por_categoria AS
SELECT usuario_id,
       date_trunc('month', fecha AT TIME ZONE 'UTC')::date AS mes,
       COALESCE(categoria, CASE tipo WHEN 'envio' THEN 'envios' END) AS categoria,
       SUM(monto_usd) AS total
FROM operacion
WHERE estado = 'completada' AND tipo IN ('gasto', 'envio')
GROUP BY 1, 2, 3;

CREATE OR REPLACE VIEW v_por_destinatario AS
SELECT o.usuario_id,
       EXTRACT(YEAR FROM o.fecha AT TIME ZONE 'UTC')::int AS anio,
       o.destinatario_id,
       d.nombre,
       SUM(o.monto_usd)    AS total,
       COUNT(*)            AS n_envios,
       SUM(o.comision_usd) AS comisiones
FROM operacion o
JOIN destinatario d ON d.id = o.destinatario_id
WHERE o.estado = 'completada' AND o.tipo = 'envio'
GROUP BY o.usuario_id, 2, o.destinatario_id, d.nombre;

-- Dos o más cobros iguales de la misma suscripción en el mismo mes.
CREATE OR REPLACE VIEW v_cobro_duplicado AS
SELECT o.usuario_id,
       o.comercio_id,
       date_trunc('month', o.fecha AT TIME ZONE 'UTC')::date AS mes,
       o.monto_origen AS monto,
       o.moneda_origen AS moneda,
       COUNT(*) AS veces
FROM operacion o
JOIN comercio c ON c.id = o.comercio_id
WHERE o.estado = 'completada' AND o.tipo = 'gasto' AND c.es_suscripcion
GROUP BY o.usuario_id, o.comercio_id, 3, o.monto_origen, o.moneda_origen
HAVING COUNT(*) > 1;

-- Tasa vigente: la más reciente por moneda (db/PLAN.md §8). Con la semilla, 1.400 ARS/USD.
CREATE OR REPLACE VIEW v_tasa_vigente AS
SELECT DISTINCT ON (moneda) moneda, unidades_por_usd, vigente_desde, fuente
FROM tasa_cambio
ORDER BY moneda, vigente_desde DESC;

CREATE OR REPLACE VIEW v_saldo AS
SELECT c.usuario_id,
       c.id AS cuenta_id,
       c.moneda,
       c.tipo,
       c.saldo,
       round(c.saldo / t.unidades_por_usd, 6) AS saldo_usd
FROM cuenta c
LEFT JOIN v_tasa_vigente t ON t.moneda = c.moneda;

-- Perfil de envíos para el riesgo: con menos de 5 envíos el umbral es 300 USD.
CREATE OR REPLACE VIEW v_perfil_envios AS
SELECT o.usuario_id,
       COUNT(*) AS n_envios,
       round(AVG(o.monto_usd), 6) AS promedio_usd,
       CASE WHEN COUNT(*) < 5 THEN 300::numeric(20,6)
            ELSE (percentile_cont(0.95) WITHIN GROUP (ORDER BY o.monto_usd))::numeric(20,6)
       END AS umbral_p95,
       array_agg(DISTINCT d.pais::text) AS paises_conocidos
FROM operacion o
JOIN destinatario d ON d.id = o.destinatario_id
WHERE o.tipo = 'envio' AND o.estado = 'completada'
GROUP BY o.usuario_id;
COMMIT;
