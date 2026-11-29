-- 057_inversiones.sql: fondos de inversión simulados (docs/modelo_datos.md §3.9,
-- docs/PLAN_CREDITO_E_INVERSIONES.md §6). Va antes de 060, 070 y 090. Idempotente.
BEGIN;
SET search_path = mandale, public;

CREATE TABLE IF NOT EXISTS fondo (
    codigo                   VARCHAR(30)   PRIMARY KEY,
    nombre                   VARCHAR(80)   NOT NULL,
    tipo                     VARCHAR(20)   NOT NULL,
    moneda                   VARCHAR(4)    NOT NULL REFERENCES moneda (codigo),
    riesgo                   SMALLINT      NOT NULL,
    perfil_minimo            VARCHAR(12)   NOT NULL,
    honorarios_anual         NUMERIC(9,6)  NOT NULL,
    comision_suscripcion     NUMERIC(9,6)  NOT NULL DEFAULT 0,
    comision_rescate         NUMERIC(9,6)  NOT NULL DEFAULT 0,
    dias_rescate_penalizado  SMALLINT      NOT NULL DEFAULT 0,
    dias_liquidacion         SMALLINT      NOT NULL,
    hora_corte               TIME          NOT NULL,
    zona_horaria             VARCHAR(40)   NOT NULL,
    minimo                   NUMERIC(20,6) NOT NULL,
    categoria_referencia     VARCHAR(30)   NOT NULL,
    descripcion              VARCHAR(300)  NOT NULL,
    activo                   BOOLEAN       NOT NULL DEFAULT true,
    CONSTRAINT ck_fondo_codigo   CHECK (codigo ~ '^[a-z0-9_]+$'),
    CONSTRAINT ck_fondo_tipo     CHECK (tipo IN ('mercado_dinero', 'renta_fija', 'renta_variable')),
    CONSTRAINT ck_fondo_riesgo   CHECK (riesgo BETWEEN 1 AND 5),
    CONSTRAINT ck_fondo_perfil   CHECK (perfil_minimo IN ('conservador', 'moderado', 'agresivo')),
    CONSTRAINT ck_fondo_costos   CHECK (honorarios_anual BETWEEN 0 AND 0.1 AND comision_suscripcion BETWEEN 0 AND 0.05
                                        AND comision_rescate BETWEEN 0 AND 0.05 AND dias_rescate_penalizado >= 0),
    CONSTRAINT ck_fondo_liquidacion CHECK (dias_liquidacion BETWEEN 0 AND 5),
    CONSTRAINT ck_fondo_minimo   CHECK (minimo > 0)
);

CREATE TABLE IF NOT EXISTS valor_cuota (
    fondo   VARCHAR(30)   NOT NULL REFERENCES fondo (codigo),
    fecha   DATE          NOT NULL,
    valor   NUMERIC(20,6) NOT NULL,
    fuente  VARCHAR(20)   NOT NULL,
    CONSTRAINT pk_valor_cuota PRIMARY KEY (fondo, fecha),
    CONSTRAINT ck_valor_cuota_valor  CHECK (valor > 0),
    CONSTRAINT ck_valor_cuota_fuente CHECK (fuente IN ('argentinadatos', 'modelo')),
    CONSTRAINT ck_valor_cuota_habil  CHECK (extract(isodow FROM fecha) < 6)
);

CREATE TABLE IF NOT EXISTS orden_fondo (
    id                  UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id          UUID          NOT NULL REFERENCES usuario (id),
    fondo               VARCHAR(30)   NOT NULL REFERENCES fondo (codigo),
    tipo                VARCHAR(20)   NOT NULL,
    estado              VARCHAR(20)   NOT NULL DEFAULT 'pendiente',
    monto               NUMERIC(20,6),
    cuotapartes         NUMERIC(20,6),
    valor_cuota         NUMERIC(20,6),
    comision            NUMERIC(20,6) NOT NULL DEFAULT 0,
    operacion_id        UUID          UNIQUE REFERENCES operacion (id),
    solicitada_en       TIMESTAMPTZ   NOT NULL DEFAULT now(),
    fecha_concertacion  DATE,
    fecha_liquidacion   DATE,
    clave_idempotencia  VARCHAR(64)   NOT NULL,
    CONSTRAINT uq_orden_idempotencia UNIQUE (usuario_id, clave_idempotencia),
    CONSTRAINT ck_orden_tipo     CHECK (tipo IN ('suscripcion', 'rescate')),
    CONSTRAINT ck_orden_estado   CHECK (estado IN ('pendiente', 'concertada', 'liquidada', 'cancelada')),
    CONSTRAINT ck_orden_positivos CHECK (monto > 0 AND cuotapartes > 0 AND valor_cuota > 0 AND comision >= 0),
    -- Suscripción: el efectivo sale al pedir (monto y operación desde el inicio).
    CONSTRAINT ck_orden_suscripcion CHECK (tipo <> 'suscripcion' OR (monto IS NOT NULL AND
                                           (estado = 'cancelada' OR operacion_id IS NOT NULL))),
    -- Rescate: se piden cuotapartes; el monto se conoce al concertar y el efectivo entra al liquidar.
    CONSTRAINT ck_orden_rescate   CHECK (tipo <> 'rescate' OR (cuotapartes IS NOT NULL
                                         AND (estado <> 'liquidada' OR operacion_id IS NOT NULL))),
    -- Concertada o liquidada: precio, cuotapartes, monto y fechas fijados
    CONSTRAINT ck_orden_concertada CHECK (estado NOT IN ('concertada', 'liquidada') OR
                                          (valor_cuota IS NOT NULL AND cuotapartes IS NOT NULL AND monto IS NOT NULL
                                           AND fecha_concertacion IS NOT NULL AND fecha_liquidacion IS NOT NULL
                                           AND fecha_liquidacion >= fecha_concertacion))
);
-- Avisos nuevos por Telegram (fase C4): cuota por vencer y rescate disponible. El CHECK de 050 se reemplaza aquí
-- para que las bases existentes también lo tomen.
ALTER TABLE notificacion DROP CONSTRAINT IF EXISTS ck_notificacion_tipo;
ALTER TABLE notificacion ADD CONSTRAINT ck_notificacion_tipo CHECK (tipo IN (
    'envio_entregado', 'cobro_duplicado', 'pausa_lista', 'cuota_por_vencer', 'rescate_disponible'));

CREATE INDEX IF NOT EXISTS ix_orden_fondo_usuario ON orden_fondo (usuario_id, solicitada_en DESC);
CREATE INDEX IF NOT EXISTS ix_orden_fondo_pendientes ON orden_fondo (estado, fecha_liquidacion)
    WHERE estado IN ('pendiente', 'concertada');

CREATE TABLE IF NOT EXISTS posicion_fondo (
    usuario_id      UUID          NOT NULL REFERENCES usuario (id),
    fondo           VARCHAR(30)   NOT NULL REFERENCES fondo (codigo),
    cuotapartes     NUMERIC(20,6) NOT NULL DEFAULT 0,
    costo_total     NUMERIC(20,6) NOT NULL DEFAULT 0,
    actualizado_en  TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT pk_posicion_fondo PRIMARY KEY (usuario_id, fondo),
    CONSTRAINT ck_posicion_no_negativa CHECK (cuotapartes >= 0 AND costo_total >= 0)
);

COMMIT;
