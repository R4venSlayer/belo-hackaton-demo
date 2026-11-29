-- 070_vistas.sql: vistas para pantallas y riesgo (db/PLAN.md, Hito 8; docs/modelo_datos.md §3.7 y §4).
--
-- Reglas comunes:
--   - Solo cuentan operaciones "completada".
--   - Meses y años se calculan en UTC (independiente de la zona de la sesión): mes = primer día del mes.
--   - Montos NUMERIC; nada de float (percentile_cont devuelve float8 y se convierte a NUMERIC(20,6)).
--   - "Enviado" = monto_usd de los envíos SIN comisión; las comisiones van aparte (§3.7).
BEGIN;
SET search_path = mandale, public;

-- Las vistas se recrean desde cero para poder cambiar columnas sin errores de CREATE OR REPLACE.
-- v_saldo depende de v_tasa_vigente: se borra primero.
DROP VIEW IF EXISTS v_saldo, v_tasa_vigente, v_movimiento, v_resumen_mensual, v_gasto_por_categoria,
                    v_por_destinatario, v_cobro_duplicado, v_perfil_envios;

-- ---------------------------------------------------------------------------
-- v_movimiento: lista de movimientos (contrato §5.3). monto_usd y monto con signo:
-- positivo entra, negativo sale. En envíos incluye la comisión (lo que salió del saldo).
-- En envíos (docs/PLAN_MULTIMONEDA.md, M1): monto = suma de los asientos del envío sobre la cuenta de su
-- moneda_origen (lo que salió de verdad, en esa moneda) y moneda = moneda_origen. Si el envío no tiene asientos
-- (datos armados a mano), se usa la regla anterior: −(monto_origen + comision_usd). monto_usd no cambia.
-- Las conversiones son una sola fila con el monto en la moneda de destino.
-- alerta = 'cobro_duplicado' en el segundo cobro (y siguientes) de una suscripción repetida en el mes.
-- ---------------------------------------------------------------------------
CREATE VIEW v_movimiento AS
SELECT
    o.id,
    o.usuario_id,
    o.fecha,
    o.tipo,
    o.estado,
    COALESCE(o.categoria, co.categoria) AS categoria,
    o.descripcion,
    COALESCE(d.nombre, co.nombre)       AS contraparte,
    COALESCE(d.id, co.id)               AS contraparte_id,
    CASE WHEN o.tipo = 'envio' THEN o.monto_destino  END AS monto_destino,
    CASE WHEN o.tipo = 'envio' THEN o.moneda_destino END AS moneda_destino,
    CASE WHEN o.tipo = 'envio' THEN o.ruta           END AS ruta,
    o.operacion_padre_id,
    CASE o.tipo
        WHEN 'envio'        THEN -(o.monto_usd + o.comision_usd)
        WHEN 'gasto'        THEN -o.monto_usd
        WHEN 'pago_credito' THEN -o.monto_usd
        WHEN 'suscripcion'  THEN -(o.monto_usd + o.comision_usd)
        WHEN 'rescate'      THEN o.monto_usd - o.comision_usd
        WHEN 'desembolso'   THEN o.monto_usd - o.comision_usd     -- lo acreditado, sin otorgamiento ni impuestos
        ELSE o.monto_usd
    END AS monto_usd,
    CASE o.tipo WHEN 'conversion' THEN o.moneda_destino ELSE o.moneda_origen END AS moneda,
    CASE o.tipo
        WHEN 'envio'        THEN COALESCE(                              -- lo que salió de la cuenta de origen (M1)
                                     (SELECT sum(a.monto)
                                      FROM asiento a
                                      JOIN cuenta c ON c.id = a.cuenta_id
                                      WHERE a.operacion_id = o.id AND c.moneda = o.moneda_origen),
                                     -(o.monto_origen + o.comision_usd))   -- respaldo sin asientos: solo correcto con origen USD
        WHEN 'gasto'        THEN -o.monto_origen
        WHEN 'conversion'   THEN o.monto_destino
        WHEN 'pago_credito' THEN -o.monto_origen
        WHEN 'suscripcion'  THEN -(o.monto_origen + o.comision_usd)   -- las suscripciones son en USD
        WHEN 'rescate'      THEN o.monto_origen - o.comision_usd
        WHEN 'desembolso'   THEN o.monto_destino                      -- neto, en la moneda del crédito
        ELSE o.monto_origen
    END AS monto,
    CASE WHEN o.tipo = 'gasto' AND co.es_suscripcion AND EXISTS (
            SELECT 1 FROM operacion p
            WHERE p.usuario_id = o.usuario_id AND p.tipo = 'gasto' AND p.estado = 'completada'
              AND p.comercio_id = o.comercio_id
              AND p.monto_origen = o.monto_origen AND p.moneda_origen = o.moneda_origen
              AND date_trunc('month', p.fecha AT TIME ZONE 'UTC') = date_trunc('month', o.fecha AT TIME ZONE 'UTC')
              AND (p.fecha, p.id) < (o.fecha, o.id))
         THEN 'cobro_duplicado'
    END AS alerta
FROM operacion o
LEFT JOIN destinatario d ON d.id = o.destinatario_id
LEFT JOIN comercio co    ON co.id = o.comercio_id
WHERE o.estado = 'completada';

-- ---------------------------------------------------------------------------
-- v_resumen_mensual: Inicio y /resumen (contrato §5.2).
-- recibido = ingresos; enviado = envíos sin comisión; gastado = gastos; comisiones = de los envíos.
-- Recargas y conversiones no cuentan.
-- ---------------------------------------------------------------------------
CREATE VIEW v_resumen_mensual AS
SELECT
    o.usuario_id,
    date_trunc('month', o.fecha AT TIME ZONE 'UTC')::date                AS mes,
    COALESCE(sum(o.monto_usd) FILTER (WHERE o.tipo = 'ingreso'), 0)     AS recibido,
    count(*) FILTER (WHERE o.tipo = 'ingreso')                           AS n_recibidos,
    COALESCE(sum(o.monto_usd) FILTER (WHERE o.tipo = 'envio'), 0)       AS enviado,
    count(*) FILTER (WHERE o.tipo = 'envio')                             AS n_envios,
    COALESCE(sum(o.monto_usd) FILTER (WHERE o.tipo = 'gasto'), 0)       AS gastado,
    count(*) FILTER (WHERE o.tipo = 'gasto')                             AS n_gastos,
    COALESCE(sum(o.comision_usd) FILTER (WHERE o.tipo = 'envio'), 0)    AS comisiones
FROM operacion o
WHERE o.estado = 'completada'
GROUP BY o.usuario_id, date_trunc('month', o.fecha AT TIME ZONE 'UTC')::date;

-- ---------------------------------------------------------------------------
-- v_gasto_por_categoria: "En qué se fue tu plata" (contrato §5.4).
-- Envíos (sin comisión) y gastos; no incluye conversiones ni recargas.
-- ---------------------------------------------------------------------------
CREATE VIEW v_gasto_por_categoria AS
SELECT
    o.usuario_id,
    date_trunc('month', o.fecha AT TIME ZONE 'UTC')::date AS mes,
    COALESCE(o.categoria, co.categoria)                   AS categoria,
    sum(o.monto_usd)                                       AS total
FROM operacion o
LEFT JOIN comercio co ON co.id = o.comercio_id
WHERE o.estado = 'completada' AND o.tipo IN ('envio', 'gasto')
GROUP BY o.usuario_id, date_trunc('month', o.fecha AT TIME ZONE 'UTC')::date, COALESCE(o.categoria, co.categoria);

-- ---------------------------------------------------------------------------
-- v_por_destinatario: totales por destinatario y año (contrato §5.5).
-- ---------------------------------------------------------------------------
CREATE VIEW v_por_destinatario AS
SELECT
    o.usuario_id,
    extract(year FROM o.fecha AT TIME ZONE 'UTC')::int AS anio,
    d.id                                                AS destinatario_id,
    d.nombre,
    sum(o.monto_usd)                                    AS total,
    count(*)                                            AS n_envios,
    sum(o.comision_usd)                                 AS comisiones
FROM operacion o
JOIN destinatario d ON d.id = o.destinatario_id
WHERE o.estado = 'completada' AND o.tipo = 'envio'
GROUP BY o.usuario_id, extract(year FROM o.fecha AT TIME ZONE 'UTC')::int, d.id, d.nombre;

-- ---------------------------------------------------------------------------
-- v_cobro_duplicado: dos o más cobros de una suscripción, mismo comercio, mismo monto y mismo mes
-- (contrato §5.7). "operaciones" = ids de los cobros, del más antiguo al más reciente.
-- ---------------------------------------------------------------------------
CREATE VIEW v_cobro_duplicado AS
SELECT
    o.usuario_id,
    o.comercio_id,
    co.nombre                                              AS comercio,
    date_trunc('month', o.fecha AT TIME ZONE 'UTC')::date AS mes,
    o.monto_origen                                         AS monto,
    o.moneda_origen                                        AS moneda,
    count(*)                                               AS veces,
    array_agg(o.id ORDER BY o.fecha, o.id)                 AS operaciones
FROM operacion o
JOIN comercio co ON co.id = o.comercio_id
WHERE o.estado = 'completada' AND o.tipo = 'gasto' AND co.es_suscripcion
GROUP BY o.usuario_id, o.comercio_id, co.nombre, date_trunc('month', o.fecha AT TIME ZONE 'UTC')::date,
         o.monto_origen, o.moneda_origen
HAVING count(*) > 1;

-- ---------------------------------------------------------------------------
-- v_tasa_vigente: la tasa más reciente de cada moneda (PENDIENTES.md: con la serie simulada se usa
-- la última disponible; con un proveedor real hay que filtrar vigente_desde <= now()).
-- ---------------------------------------------------------------------------
CREATE VIEW v_tasa_vigente AS
SELECT DISTINCT ON (t.moneda)
    t.moneda,
    t.unidades_por_usd,
    t.vigente_desde
FROM tasa_cambio t
ORDER BY t.moneda, t.vigente_desde DESC;

-- ---------------------------------------------------------------------------
-- v_saldo: saldos por cuenta y su equivalente en USD con la tasa vigente (contrato §5.1).
-- saldo_usd con 6 decimales; el redondeo para mostrar lo hace el cliente.
-- ---------------------------------------------------------------------------
CREATE VIEW v_saldo AS
SELECT
    c.usuario_id,
    c.id                                        AS cuenta_id,
    c.moneda,
    c.tipo,
    c.saldo,
    t.unidades_por_usd                          AS tasa,
    round(c.saldo / t.unidades_por_usd, 6)      AS saldo_usd
FROM cuenta c
LEFT JOIN v_tasa_vigente t ON t.moneda = c.moneda;

-- ---------------------------------------------------------------------------
-- v_perfil_envios: perfil de riesgo (envíos completados). Incluye a quien aún no envió (n_envios 0).
-- umbral_p95 = percentil 95 del monto; con menos de 5 envíos, 300 USD.
-- ---------------------------------------------------------------------------
CREATE VIEW v_perfil_envios AS
SELECT
    u.id                                                        AS usuario_id,
    count(o.id)                                                 AS n_envios,
    round(avg(o.monto_usd), 6)                                  AS promedio_usd,
    CASE WHEN count(o.id) < 5 THEN 300::numeric(20,6)
         ELSE round((percentile_cont(0.95) WITHIN GROUP (ORDER BY o.monto_usd))::numeric, 6)
    END                                                         AS umbral_p95,
    COALESCE(array_agg(DISTINCT d.pais) FILTER (WHERE d.pais IS NOT NULL), '{}')  AS paises_conocidos
FROM usuario u
LEFT JOIN operacion o    ON o.usuario_id = u.id AND o.tipo = 'envio' AND o.estado = 'completada'
LEFT JOIN destinatario d ON d.id = o.destinatario_id
GROUP BY u.id;

COMMIT;
