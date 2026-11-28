-- Operaciones y libro mayor: operacion, asiento (§3.3, §3.7)
BEGIN;
SET search_path = mandale, public;

CREATE TABLE IF NOT EXISTS operacion (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id          UUID NOT NULL REFERENCES usuario(id),
    tipo                TEXT NOT NULL CHECK (tipo IN ('ingreso','envio','gasto','recarga','conversion')),
    estado              TEXT NOT NULL CHECK (estado IN ('pendiente','pausada','completada','cancelada','fallida')),
    monto_origen        NUMERIC(20,6) NOT NULL CHECK (monto_origen > 0),
    moneda_origen       VARCHAR(4) NOT NULL REFERENCES moneda(codigo),
    monto_destino       NUMERIC(20,6) CHECK (monto_destino > 0),
    moneda_destino      VARCHAR(4) REFERENCES moneda(codigo),
    monto_usd           NUMERIC(20,6) NOT NULL CHECK (monto_usd > 0),
    tasa_aplicada       NUMERIC(20,6),
    comision_usd        NUMERIC(20,6) NOT NULL DEFAULT 0 CHECK (comision_usd >= 0),
    ruta                TEXT CHECK (ruta IN ('dolar_digital_qr','transferencia_bancaria')),
    destinatario_id     UUID REFERENCES destinatario(id),
    comercio_id         UUID REFERENCES comercio(id),
    categoria           VARCHAR(30) REFERENCES categoria(codigo),
    descripcion         TEXT CHECK (length(descripcion) <= 200),
    mensaje             TEXT CHECK (length(mensaje) <= 200),
    dispositivo_id      UUID REFERENCES dispositivo(id),
    operacion_padre_id  UUID REFERENCES operacion(id),
    disponible_desde    TIMESTAMPTZ,
    clave_idempotencia  TEXT NOT NULL CHECK (length(clave_idempotencia) <= 64),
    fecha               TIMESTAMPTZ NOT NULL DEFAULT now(),
    completada_en       TIMESTAMPTZ,
    creado_en           TIMESTAMPTZ NOT NULL DEFAULT now(),
    actualizado_en      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_operacion_idempotencia UNIQUE (usuario_id, clave_idempotencia),
    CONSTRAINT ck_envio      CHECK (tipo <> 'envio' OR (destinatario_id IS NOT NULL AND comercio_id IS NULL)),
    CONSTRAINT ck_gasto      CHECK (tipo <> 'gasto' OR (comercio_id IS NOT NULL AND destinatario_id IS NULL)),
    CONSTRAINT ck_sin_contraparte CHECK (tipo NOT IN ('ingreso','recarga','conversion')
                                         OR (destinatario_id IS NULL AND comercio_id IS NULL)),
    CONSTRAINT ck_pausada    CHECK (estado <> 'pausada' OR disponible_desde IS NOT NULL),
    CONSTRAINT ck_completada CHECK (estado <> 'completada' OR completada_en IS NOT NULL),
    CONSTRAINT ck_destino    CHECK ((moneda_destino IS NULL) = (monto_destino IS NULL))
);
CREATE INDEX IF NOT EXISTS ix_operacion_usuario_fecha      ON operacion (usuario_id, fecha DESC);
CREATE INDEX IF NOT EXISTS ix_operacion_usuario_tipo_fecha ON operacion (usuario_id, tipo, fecha);
CREATE INDEX IF NOT EXISTS ix_operacion_usuario_dest_fecha ON operacion (usuario_id, destinatario_id, fecha);
CREATE INDEX IF NOT EXISTS ix_operacion_pausadas           ON operacion (estado, disponible_desde) WHERE estado = 'pausada';

CREATE TABLE IF NOT EXISTS asiento (
    id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    operacion_id      UUID NOT NULL REFERENCES operacion(id),
    cuenta_id         UUID NOT NULL REFERENCES cuenta(id),
    monto             NUMERIC(20,6) NOT NULL CHECK (monto <> 0),
    saldo_resultante  NUMERIC(20,6) NOT NULL DEFAULT 0,  -- lo calcula fn_aplicar_asiento
    creado_en         TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_asiento_operacion_cuenta UNIQUE (operacion_id, cuenta_id)
);
CREATE INDEX IF NOT EXISTS ix_asiento_cuenta_creado ON asiento (cuenta_id, creado_en);
CREATE INDEX IF NOT EXISTS ix_asiento_operacion     ON asiento (operacion_id);
COMMIT;
