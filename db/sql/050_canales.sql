-- 050_canales.sql: vinculación con Telegram y notificaciones (docs/modelo_datos.md §3.5).
BEGIN;
SET search_path = mandale, public;

CREATE TABLE IF NOT EXISTS token_vinculacion (
    id          UUID        NOT NULL DEFAULT gen_random_uuid(),
    usuario_id  UUID        NOT NULL,
    token_hash  CHAR(64)    NOT NULL,   -- SHA-256 del token; nunca el token
    expira_en   TIMESTAMPTZ NOT NULL,   -- creado + 10 min
    usado_en    TIMESTAMPTZ,            -- un solo uso
    creado_en   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_token_vinculacion PRIMARY KEY (id),
    CONSTRAINT fk_token_usuario FOREIGN KEY (usuario_id) REFERENCES usuario (id),
    CONSTRAINT uq_token_hash UNIQUE (token_hash),
    CONSTRAINT ck_token_hash CHECK (token_hash ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_token_vigencia CHECK (expira_en > creado_en)
);

CREATE INDEX IF NOT EXISTS ix_token_usuario ON token_vinculacion (usuario_id);

CREATE TABLE IF NOT EXISTS vinculo_telegram (
    id               UUID        NOT NULL DEFAULT gen_random_uuid(),
    usuario_id       UUID        NOT NULL,
    chat_id          BIGINT      NOT NULL,
    activo           BOOLEAN     NOT NULL,
    vinculado_en     TIMESTAMPTZ NOT NULL,
    desvinculado_en  TIMESTAMPTZ,
    CONSTRAINT pk_vinculo_telegram PRIMARY KEY (id),
    CONSTRAINT fk_vinculo_usuario FOREIGN KEY (usuario_id) REFERENCES usuario (id),
    -- Activo = sin fecha de desvínculo
    CONSTRAINT ck_vinculo_activo CHECK (activo = (desvinculado_en IS NULL)),
    CONSTRAINT ck_vinculo_fechas CHECK (desvinculado_en >= vinculado_en)
);

-- Un chat solo puede estar vinculado (activo) a una persona a la vez
CREATE UNIQUE INDEX IF NOT EXISTS uq_vinculo_chat_activo ON vinculo_telegram (chat_id) WHERE activo;
-- Una persona tiene como máximo un chat activo (docs/DECISIONES.md D4). Reemplaza al índice
-- no único ix_vinculo_usuario de versiones anteriores.
DROP INDEX IF EXISTS ix_vinculo_usuario;
CREATE UNIQUE INDEX IF NOT EXISTS uq_vinculo_usuario_activo ON vinculo_telegram (usuario_id) WHERE activo;

CREATE TABLE IF NOT EXISTS notificacion (
    id          UUID        NOT NULL DEFAULT gen_random_uuid(),
    usuario_id  UUID        NOT NULL,
    canal       VARCHAR(20) NOT NULL,
    tipo        VARCHAR(30) NOT NULL,
    payload     JSONB       NOT NULL,
    estado      VARCHAR(20) NOT NULL,
    creado_en   TIMESTAMPTZ NOT NULL DEFAULT now(),
    enviada_en  TIMESTAMPTZ,
    CONSTRAINT pk_notificacion PRIMARY KEY (id),
    CONSTRAINT fk_notificacion_usuario FOREIGN KEY (usuario_id) REFERENCES usuario (id),
    CONSTRAINT ck_notificacion_canal  CHECK (canal IN ('telegram', 'push', 'email')),
    CONSTRAINT ck_notificacion_tipo   CHECK (tipo IN ('envio_entregado', 'cobro_duplicado', 'pausa_lista')),
    CONSTRAINT ck_notificacion_estado CHECK (estado IN ('pendiente', 'enviada', 'fallida')),
    CONSTRAINT ck_notificacion_enviada CHECK (estado <> 'enviada' OR enviada_en IS NOT NULL),
    CONSTRAINT ck_notificacion_payload CHECK (jsonb_typeof(payload) = 'object')
);

CREATE INDEX IF NOT EXISTS ix_notificacion_usuario_creado ON notificacion (usuario_id, creado_en DESC);

COMMIT;
