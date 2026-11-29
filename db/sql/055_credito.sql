-- 055_credito.sql: crédito para personas sin historial (docs/modelo_datos.md §3.8,
-- docs/PLAN_CREDITO_E_INVERSIONES.md §5).
--
-- Va antes de 060 (triggers de actualizado_en), 070 (vistas) y 090 (permisos): así las tablas nuevas
-- reciben los mismos triggers y permisos que el resto. Idempotente.
BEGIN;
SET search_path = mandale, public;

-- Tipos de operación nuevos (§3.7). El CHECK de 030 se crea en línea: se reemplaza aquí para que las
-- bases existentes también lo tomen.
ALTER TABLE operacion DROP CONSTRAINT IF EXISTS ck_operacion_tipo;
ALTER TABLE operacion ADD CONSTRAINT ck_operacion_tipo CHECK (tipo IN (
    'ingreso', 'envio', 'gasto', 'recarga', 'conversion',
    'desembolso', 'pago_credito', 'suscripcion', 'rescate'));
ALTER TABLE operacion DROP CONSTRAINT IF EXISTS ck_sin_contraparte;
ALTER TABLE operacion ADD CONSTRAINT ck_sin_contraparte CHECK (
    tipo NOT IN ('ingreso', 'recarga', 'conversion', 'desembolso', 'pago_credito', 'suscripcion', 'rescate')
    OR (destinatario_id IS NULL AND comercio_id IS NULL));

-- ---------------------------------------------------------------------------
-- Perfil verificado por un asesor. Sin segmento, nacionalidad, género ni edad: no se puntúa con eso.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS perfil_financiero (
    usuario_id                  UUID          PRIMARY KEY REFERENCES usuario (id),
    categoria_asesor            CHAR(1)       NOT NULL,
    ingreso_mensual_verificado  NUMERIC(20,6) NOT NULL,
    moneda_ingreso              VARCHAR(4)    NOT NULL REFERENCES moneda (codigo),
    fuente_ingreso              VARCHAR(30)   NOT NULL,
    obligaciones_mensuales      NUMERIC(20,6) NOT NULL DEFAULT 0,
    perfil_inversor             VARCHAR(12)   NOT NULL,
    verificado_por              VARCHAR(80)   NOT NULL,
    verificado_en               TIMESTAMPTZ   NOT NULL,
    vigente_hasta               TIMESTAMPTZ   NOT NULL,
    creado_en                   TIMESTAMPTZ   NOT NULL DEFAULT now(),
    actualizado_en              TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT ck_perfil_categoria   CHECK (categoria_asesor IN ('A', 'B', 'C', 'D', 'E')),
    CONSTRAINT ck_perfil_montos      CHECK (ingreso_mensual_verificado >= 0 AND obligaciones_mensuales >= 0),
    CONSTRAINT ck_perfil_fuente      CHECK (fuente_ingreso IN ('freelance_exterior', 'cuenta_propia', 'empleo',
                                                               'remesas', 'otro')),
    CONSTRAINT ck_perfil_inversor    CHECK (perfil_inversor IN ('conservador', 'moderado', 'agresivo')),
    CONSTRAINT ck_perfil_vigencia    CHECK (vigente_hasta > verificado_en)
);

-- ---------------------------------------------------------------------------
-- Referencia: parámetros por país de residencia y tarifas por categoría (datos en 085)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS parametro_pais_credito (
    pais                  CHAR(2)      PRIMARY KEY REFERENCES pais (codigo),
    iva_interes           NUMERIC(9,6) NOT NULL,
    impuesto_desembolso   NUMERIC(9,6) NOT NULL,
    tope_tea              NUMERIC(9,6),
    dias_arrepentimiento  SMALLINT     NOT NULL,
    factor_punitorio      NUMERIC(9,6) NOT NULL,
    fuente                VARCHAR(200) NOT NULL,
    CONSTRAINT ck_parametro_fracciones CHECK (iva_interes BETWEEN 0 AND 1 AND impuesto_desembolso BETWEEN 0 AND 1
                                              AND factor_punitorio BETWEEN 0 AND 1),
    CONSTRAINT ck_parametro_tope       CHECK (tope_tea > 0),
    CONSTRAINT ck_parametro_dias       CHECK (dias_arrepentimiento >= 0)
);

CREATE TABLE IF NOT EXISTS tarifa_credito (
    id                     UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    producto               VARCHAR(20)   NOT NULL,
    categoria              CHAR(1)       NOT NULL,
    moneda                 VARCHAR(4)    NOT NULL REFERENCES moneda (codigo),
    tna                    NUMERIC(9,6)  NOT NULL,
    comision_otorgamiento  NUMERIC(9,6)  NOT NULL,
    seguro_mensual         NUMERIC(9,6)  NOT NULL,
    monto_min              NUMERIC(20,6) NOT NULL,
    monto_max              NUMERIC(20,6) NOT NULL,
    plazo_min_meses        SMALLINT      NOT NULL,
    plazo_max_meses        SMALLINT      NOT NULL,
    garantia               NUMERIC(9,6),
    vigente_desde          TIMESTAMPTZ   NOT NULL,
    CONSTRAINT uq_tarifa UNIQUE (producto, categoria, moneda, vigente_desde),
    CONSTRAINT ck_tarifa_producto  CHECK (producto IN ('personal', 'constructor')),
    CONSTRAINT ck_tarifa_categoria CHECK (categoria IN ('A', 'B', 'C', 'D', 'E')),
    CONSTRAINT ck_tarifa_tasas     CHECK (tna > 0 AND tna < 5 AND comision_otorgamiento BETWEEN 0 AND 0.2
                                          AND seguro_mensual BETWEEN 0 AND 0.05),
    CONSTRAINT ck_tarifa_montos    CHECK (monto_min > 0 AND monto_max >= monto_min),
    CONSTRAINT ck_tarifa_plazos    CHECK (plazo_min_meses >= 1 AND plazo_max_meses >= plazo_min_meses
                                          AND plazo_max_meses <= 60),
    CONSTRAINT ck_tarifa_garantia  CHECK ((producto = 'constructor') = (garantia IS NOT NULL)
                                          AND (garantia IS NULL OR garantia BETWEEN 0 AND 1))
);

-- ---------------------------------------------------------------------------
-- Evaluación, oferta, crédito, cuotas y pagos
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS evaluacion_credito (
    id                   UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id           UUID          NOT NULL REFERENCES usuario (id),
    puntaje              SMALLINT      NOT NULL,
    categoria            CHAR(1)       NOT NULL,
    factores             JSONB         NOT NULL,
    moneda               VARCHAR(4)    NOT NULL REFERENCES moneda (codigo),
    ingreso_considerado  NUMERIC(20,6) NOT NULL,
    cuota_maxima         NUMERIC(20,6) NOT NULL,
    limite               NUMERIC(20,6) NOT NULL,
    producto             VARCHAR(20),
    version_reglas       VARCHAR(20)   NOT NULL,
    creada_en            TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT ck_evaluacion_credito_puntaje   CHECK (puntaje BETWEEN 0 AND 1000),
    CONSTRAINT ck_evaluacion_credito_categoria CHECK (categoria IN ('A', 'B', 'C', 'D', 'E')),
    CONSTRAINT ck_evaluacion_credito_factores  CHECK (jsonb_typeof(factores) = 'array'),
    CONSTRAINT ck_evaluacion_credito_montos    CHECK (ingreso_considerado >= 0 AND cuota_maxima >= 0 AND limite >= 0),
    CONSTRAINT ck_evaluacion_credito_producto  CHECK ((producto IN ('personal', 'constructor') AND limite > 0)
                                                      OR (producto IS NULL AND limite = 0))
);
CREATE INDEX IF NOT EXISTS ix_evaluacion_credito_usuario ON evaluacion_credito (usuario_id, creada_en DESC);

CREATE TABLE IF NOT EXISTS oferta_credito (
    id                  UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    evaluacion_id       UUID          NOT NULL REFERENCES evaluacion_credito (id),
    usuario_id          UUID          NOT NULL REFERENCES usuario (id),
    producto            VARCHAR(20)   NOT NULL,
    moneda              VARCHAR(4)    NOT NULL REFERENCES moneda (codigo),
    monto               NUMERIC(20,6) NOT NULL,
    plazo_meses         SMALLINT      NOT NULL,
    tna                 NUMERIC(9,6)  NOT NULL,
    tea                 NUMERIC(9,6)  NOT NULL,
    cft                 NUMERIC(9,6)  NOT NULL,
    cuota               NUMERIC(20,6) NOT NULL,
    total_a_pagar       NUMERIC(20,6) NOT NULL,
    otorgamiento        NUMERIC(20,6) NOT NULL,
    impuestos           NUMERIC(20,6) NOT NULL,
    monto_neto          NUMERIC(20,6) NOT NULL,
    cronograma          JSONB         NOT NULL,
    estado              VARCHAR(20)   NOT NULL DEFAULT 'ofrecida',
    vence_en            TIMESTAMPTZ   NOT NULL,
    clave_idempotencia  VARCHAR(64)   NOT NULL,
    creada_en           TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT uq_oferta_idempotencia UNIQUE (usuario_id, clave_idempotencia),
    CONSTRAINT ck_oferta_producto  CHECK (producto IN ('personal', 'constructor')),
    CONSTRAINT ck_oferta_estado    CHECK (estado IN ('ofrecida', 'aceptada', 'vencida', 'rechazada')),
    CONSTRAINT ck_oferta_montos    CHECK (monto > 0 AND plazo_meses BETWEEN 1 AND 60 AND tna > 0 AND tea >= tna
                                          AND cft > 0 AND cuota > 0 AND total_a_pagar >= monto
                                          AND otorgamiento >= 0 AND impuestos >= 0),
    CONSTRAINT ck_oferta_neto      CHECK (monto_neto = monto - otorgamiento - impuestos AND monto_neto > 0),
    CONSTRAINT ck_oferta_cronograma CHECK (jsonb_typeof(cronograma) = 'array'),
    CONSTRAINT ck_oferta_vence     CHECK (vence_en > creada_en)
);
CREATE INDEX IF NOT EXISTS ix_oferta_credito_usuario ON oferta_credito (usuario_id, creada_en DESC);

CREATE TABLE IF NOT EXISTS credito (
    id                     UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id             UUID          NOT NULL REFERENCES usuario (id),
    oferta_id              UUID          NOT NULL UNIQUE REFERENCES oferta_credito (id),
    producto               VARCHAR(20)   NOT NULL,
    moneda                 VARCHAR(4)    NOT NULL REFERENCES moneda (codigo),
    monto                  NUMERIC(20,6) NOT NULL,
    plazo_meses            SMALLINT      NOT NULL,
    tna                    NUMERIC(9,6)  NOT NULL,
    tea                    NUMERIC(9,6)  NOT NULL,
    cft                    NUMERIC(9,6)  NOT NULL,
    cuota                  NUMERIC(20,6) NOT NULL,
    saldo_capital          NUMERIC(20,6) NOT NULL,
    estado                 VARCHAR(20)   NOT NULL DEFAULT 'vigente',
    operacion_desembolso_id UUID         NOT NULL UNIQUE REFERENCES operacion (id),
    cuenta_garantia_id     UUID          REFERENCES cuenta (id),
    monto_garantia         NUMERIC(20,6),
    debito_automatico      BOOLEAN       NOT NULL DEFAULT false,
    otorgado_en            TIMESTAMPTZ   NOT NULL,
    cancelado_en           TIMESTAMPTZ,
    creado_en              TIMESTAMPTZ   NOT NULL DEFAULT now(),
    actualizado_en         TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT ck_credito_producto CHECK (producto IN ('personal', 'constructor')),
    CONSTRAINT ck_credito_estado   CHECK (estado IN ('vigente', 'en_mora', 'cancelado', 'arrepentido')),
    CONSTRAINT ck_credito_montos   CHECK (monto > 0 AND plazo_meses BETWEEN 1 AND 60 AND cuota > 0
                                          AND saldo_capital BETWEEN 0 AND monto),
    CONSTRAINT ck_credito_garantia CHECK ((producto = 'constructor')
                                          = (cuenta_garantia_id IS NOT NULL AND monto_garantia > 0)),
    CONSTRAINT ck_credito_cancelado CHECK ((estado IN ('cancelado', 'arrepentido')) = (cancelado_en IS NOT NULL)),
    CONSTRAINT ck_credito_saldo_cero CHECK (estado NOT IN ('cancelado', 'arrepentido') OR saldo_capital = 0)
);
CREATE INDEX IF NOT EXISTS ix_credito_usuario ON credito (usuario_id, estado);

CREATE TABLE IF NOT EXISTS cuota (
    id           UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    credito_id   UUID          NOT NULL REFERENCES credito (id),
    numero       SMALLINT      NOT NULL,
    vencimiento  DATE          NOT NULL,
    capital      NUMERIC(20,6) NOT NULL,
    interes      NUMERIC(20,6) NOT NULL,
    iva          NUMERIC(20,6) NOT NULL DEFAULT 0,
    seguro       NUMERIC(20,6) NOT NULL DEFAULT 0,
    punitorio    NUMERIC(20,6) NOT NULL DEFAULT 0,
    pagado       NUMERIC(20,6) NOT NULL DEFAULT 0,
    estado       VARCHAR(20)   NOT NULL DEFAULT 'pendiente',
    pagada_en    TIMESTAMPTZ,
    CONSTRAINT uq_cuota_numero UNIQUE (credito_id, numero),
    CONSTRAINT ck_cuota_numero CHECK (numero >= 1),
    CONSTRAINT ck_cuota_montos CHECK (capital >= 0 AND interes >= 0 AND iva >= 0 AND seguro >= 0
                                      AND punitorio >= 0 AND pagado >= 0
                                      AND pagado <= capital + interes + iva + seguro + punitorio),
    CONSTRAINT ck_cuota_estado CHECK (estado IN ('pendiente', 'pagada', 'vencida')),
    CONSTRAINT ck_cuota_pagada CHECK ((estado = 'pagada') = (pagada_en IS NOT NULL)
                                      AND (estado <> 'pagada' OR pagado = capital + interes + iva + seguro + punitorio))
);
CREATE INDEX IF NOT EXISTS ix_cuota_vencimiento ON cuota (estado, vencimiento);

CREATE TABLE IF NOT EXISTS pago_credito (
    operacion_id  UUID          PRIMARY KEY REFERENCES operacion (id),
    credito_id    UUID          NOT NULL REFERENCES credito (id),
    monto         NUMERIC(20,6) NOT NULL,
    imputacion    JSONB         NOT NULL,
    creado_en     TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT ck_pago_credito_monto      CHECK (monto > 0),
    CONSTRAINT ck_pago_credito_imputacion CHECK (jsonb_typeof(imputacion) = 'object')
);
CREATE INDEX IF NOT EXISTS ix_pago_credito_credito ON pago_credito (credito_id);

COMMIT;
