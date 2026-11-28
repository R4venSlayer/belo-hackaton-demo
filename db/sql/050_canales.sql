-- Canales: token_vinculacion, vinculo_telegram, notificacion (§3.5)
BEGIN;
SET search_path = mandale, public;

CREATE TABLE IF NOT EXISTS token_vinculacion (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id  UUID NOT NULL REFERENCES usuario(id),
    token_hash  CHAR(64) NOT NULL UNIQUE,
    expira_en   TIMESTAMPTZ NOT NULL,
    usado_en    TIMESTAMPTZ,
    creado_en   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS vinculo_telegram (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id       UUID NOT NULL REFERENCES usuario(id),
    chat_id          BIGINT NOT NULL,
    activo           BOOLEAN NOT NULL DEFAULT true,
    vinculado_en     TIMESTAMPTZ NOT NULL DEFAULT now(),
    desvinculado_en  TIMESTAMPTZ
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_vinculo_chat_activo ON vinculo_telegram (chat_id) WHERE activo;
CREATE INDEX IF NOT EXISTS ix_vinculo_usuario ON vinculo_telegram (usuario_id);

CREATE TABLE IF NOT EXISTS notificacion (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id  UUID NOT NULL REFERENCES usuario(id),
    canal       TEXT NOT NULL CHECK (canal IN ('telegram','push','email')),
    tipo        TEXT NOT NULL CHECK (length(tipo) <= 30),
    payload     JSONB NOT NULL DEFAULT '{}'::jsonb,
    estado      TEXT NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente','enviada','fallida')),
    creado_en   TIMESTAMPTZ NOT NULL DEFAULT now(),
    enviada_en  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_notificacion_usuario ON notificacion (usuario_id, creado_en);
COMMIT;
