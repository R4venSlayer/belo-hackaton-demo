-- 030_operaciones.sql: operaciones y libro mayor (docs/modelo_datos.md §3.3 y §3.7).
-- La operación es el hecho de negocio; los asientos son su efecto contable.
-- El saldo de la cuenta lo mantiene el trigger fn_aplicar_asiento (060_funciones.sql, Hito 4).
BEGIN;
SET search_path = mandale, public;

CREATE TABLE IF NOT EXISTS operacion (
    id                  UUID          NOT NULL DEFAULT gen_random_uuid(),
    usuario_id          UUID          NOT NULL,
    tipo                VARCHAR(20)   NOT NULL,
    estado              VARCHAR(20)   NOT NULL,
    monto_origen        NUMERIC(20,6) NOT NULL,   -- siempre positivo; en envíos, SIN comisión
    moneda_origen       VARCHAR(4)    NOT NULL,
    monto_destino       NUMERIC(20,6),            -- lo que llega (envíos y conversiones)
    moneda_destino      VARCHAR(4),
    monto_usd           NUMERIC(20,6) NOT NULL,   -- equivalente en USD al momento
    tasa_aplicada       NUMERIC(20,6),            -- copia de la tasa usada (no FK)
    comision_usd        NUMERIC(20,6) NOT NULL DEFAULT 0,
    ruta                VARCHAR(30),
    destinatario_id     UUID,
    comercio_id         UUID,
    categoria           VARCHAR(30),
    descripcion         VARCHAR(200),
    mensaje             VARCHAR(200),
    dispositivo_id      UUID,
    operacion_padre_id  UUID,                     -- ej. la conversión que financia un envío
    disponible_desde    TIMESTAMPTZ,              -- fin de la pausa de seguridad
    clave_idempotencia  VARCHAR(64)   NOT NULL,
    fecha               TIMESTAMPTZ   NOT NULL,
    completada_en       TIMESTAMPTZ,
    creado_en           TIMESTAMPTZ   NOT NULL DEFAULT now(),
    actualizado_en      TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT pk_operacion PRIMARY KEY (id),
    CONSTRAINT fk_operacion_usuario        FOREIGN KEY (usuario_id)         REFERENCES usuario (id),
    CONSTRAINT fk_operacion_moneda_origen  FOREIGN KEY (moneda_origen)      REFERENCES moneda (codigo),
    CONSTRAINT fk_operacion_moneda_destino FOREIGN KEY (moneda_destino)     REFERENCES moneda (codigo),
    CONSTRAINT fk_operacion_destinatario   FOREIGN KEY (destinatario_id)    REFERENCES destinatario (id),
    CONSTRAINT fk_operacion_comercio       FOREIGN KEY (comercio_id)        REFERENCES comercio (id),
    CONSTRAINT fk_operacion_categoria      FOREIGN KEY (categoria)          REFERENCES categoria (codigo),
    CONSTRAINT fk_operacion_dispositivo    FOREIGN KEY (dispositivo_id)     REFERENCES dispositivo (id),
    CONSTRAINT fk_operacion_padre          FOREIGN KEY (operacion_padre_id) REFERENCES operacion (id),
    CONSTRAINT uq_operacion_idempotencia UNIQUE (usuario_id, clave_idempotencia),
    CONSTRAINT ck_operacion_tipo   CHECK (tipo IN ('ingreso', 'envio', 'gasto', 'recarga', 'conversion')),
    CONSTRAINT ck_operacion_estado CHECK (estado IN ('pendiente', 'pausada', 'completada', 'cancelada', 'fallida')),
    CONSTRAINT ck_operacion_ruta   CHECK (ruta IN ('dolar_digital_qr', 'transferencia_bancaria')),
    CONSTRAINT ck_operacion_montos CHECK (monto_origen > 0 AND monto_usd > 0 AND comision_usd >= 0),
    CONSTRAINT ck_operacion_monto_destino CHECK (monto_destino > 0),
    CONSTRAINT ck_operacion_tasa   CHECK (tasa_aplicada > 0),
    -- Reglas de coherencia (db/PLAN.md §4)
    CONSTRAINT ck_envio      CHECK (tipo <> 'envio' OR (destinatario_id IS NOT NULL AND comercio_id IS NULL)),
    CONSTRAINT ck_gasto      CHECK (tipo <> 'gasto' OR (comercio_id IS NOT NULL AND destinatario_id IS NULL)),
    CONSTRAINT ck_sin_contraparte CHECK (tipo NOT IN ('ingreso', 'recarga', 'conversion')
                                         OR (destinatario_id IS NULL AND comercio_id IS NULL)),
    CONSTRAINT ck_pausada    CHECK (estado <> 'pausada' OR disponible_desde IS NOT NULL),
    CONSTRAINT ck_completada CHECK (estado <> 'completada' OR completada_en IS NOT NULL),
    CONSTRAINT ck_destino    CHECK ((moneda_destino IS NULL) = (monto_destino IS NULL)),
    CONSTRAINT ck_no_es_su_propio_padre CHECK (operacion_padre_id <> id)
);

CREATE INDEX IF NOT EXISTS ix_operacion_usuario_fecha      ON operacion (usuario_id, fecha DESC);
CREATE INDEX IF NOT EXISTS ix_operacion_usuario_tipo_fecha ON operacion (usuario_id, tipo, fecha);
CREATE INDEX IF NOT EXISTS ix_operacion_usuario_dest_fecha ON operacion (usuario_id, destinatario_id, fecha);
-- Pausas por vencer. Dentro del índice parcial "estado" es constante, por eso no se incluye (PENDIENTES.md)
CREATE INDEX IF NOT EXISTS ix_operacion_pausadas           ON operacion (disponible_desde) WHERE estado = 'pausada';

CREATE TABLE IF NOT EXISTS asiento (
    id                BIGINT GENERATED ALWAYS AS IDENTITY,
    operacion_id      UUID          NOT NULL,
    cuenta_id         UUID          NOT NULL,
    monto             NUMERIC(20,6) NOT NULL,   -- con signo: positivo entra, negativo sale
    saldo_resultante  NUMERIC(20,6) NOT NULL,   -- lo calcula fn_aplicar_asiento (Hito 4)
    creado_en         TIMESTAMPTZ   NOT NULL DEFAULT now(),   -- momento contable (orden cronológico)
    CONSTRAINT pk_asiento PRIMARY KEY (id),
    CONSTRAINT fk_asiento_operacion FOREIGN KEY (operacion_id) REFERENCES operacion (id),
    CONSTRAINT fk_asiento_cuenta    FOREIGN KEY (cuenta_id)    REFERENCES cuenta (id),
    -- Una operación afecta cada cuenta una sola vez (también sirve para cargas idempotentes)
    CONSTRAINT uq_asiento_operacion_cuenta UNIQUE (operacion_id, cuenta_id),
    CONSTRAINT ck_asiento_monto CHECK (monto <> 0),
    CONSTRAINT ck_asiento_saldo CHECK (saldo_resultante >= 0)
);

CREATE INDEX IF NOT EXISTS ix_asiento_cuenta_creado ON asiento (cuenta_id, creado_en);
CREATE INDEX IF NOT EXISTS ix_asiento_operacion     ON asiento (operacion_id);

COMMIT;
