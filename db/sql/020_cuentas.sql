-- Usuarios y cuentas: usuario, cuenta, dispositivo, destinatario, preferencia (§3.2, §3.5)
BEGIN;
SET search_path = mandale, public;

CREATE TABLE IF NOT EXISTS usuario (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    -- Usuario de Django con el que inicia sesión (lo crea migrate en public). NULL = sin acceso a la app.
    auth_user_id     INTEGER UNIQUE REFERENCES public.auth_user(id) ON DELETE SET NULL,
    email            VARCHAR(254) NOT NULL UNIQUE CHECK (email = lower(email)),
    nombre           TEXT NOT NULL CHECK (length(nombre) <= 120),
    pais_residencia  CHAR(2) NOT NULL REFERENCES pais(codigo),
    segmento         TEXT NOT NULL CHECK (segmento IN ('migrante','freelancer','familia')),
    fecha_registro   TIMESTAMPTZ NOT NULL DEFAULT now(),
    estado           TEXT NOT NULL DEFAULT 'activo' CHECK (estado IN ('activo','bloqueado','cerrado')),
    creado_en        TIMESTAMPTZ NOT NULL DEFAULT now(),
    actualizado_en   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Actualiza volúmenes del prototipo anterior sin perder operaciones ni saldos.
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM information_schema.columns
                   WHERE table_schema='mandale' AND table_name='usuario' AND column_name='email') THEN
        ALTER TABLE usuario ADD COLUMN email VARCHAR(254);
        UPDATE usuario SET email = 'usuario-' || id::text || '@ejemplo.test';
        ALTER TABLE usuario ALTER COLUMN email SET NOT NULL,
            ADD UNIQUE (email), ADD CHECK (email = lower(email));
    END IF;
END;
$$;
ALTER TABLE usuario ADD COLUMN IF NOT EXISTS auth_user_id INTEGER UNIQUE
    REFERENCES public.auth_user(id) ON DELETE SET NULL;

CREATE TABLE IF NOT EXISTS cuenta (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id      UUID NOT NULL REFERENCES usuario(id),
    moneda          VARCHAR(4) NOT NULL REFERENCES moneda(codigo),
    tipo            TEXT NOT NULL DEFAULT 'principal' CHECK (tipo IN ('principal','ahorro')),
    saldo           NUMERIC(20,6) NOT NULL DEFAULT 0 CHECK (saldo >= 0),
    version         INTEGER NOT NULL DEFAULT 0,
    creado_en       TIMESTAMPTZ NOT NULL DEFAULT now(),
    actualizado_en  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_cuenta_usuario_moneda_tipo UNIQUE (usuario_id, moneda, tipo)
);

CREATE TABLE IF NOT EXISTS dispositivo (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id   UUID NOT NULL REFERENCES usuario(id),
    huella_hash  CHAR(64) NOT NULL,
    etiqueta     TEXT CHECK (length(etiqueta) <= 60),
    primer_uso   TIMESTAMPTZ NOT NULL DEFAULT now(),
    ultimo_uso   TIMESTAMPTZ NOT NULL DEFAULT now(),
    confiable    BOOLEAN NOT NULL DEFAULT false,
    CONSTRAINT uq_dispositivo_usuario_huella UNIQUE (usuario_id, huella_hash)
);

CREATE TABLE IF NOT EXISTS destinatario (
    id                         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    usuario_id                 UUID NOT NULL REFERENCES usuario(id),
    nombre                     TEXT NOT NULL CHECK (length(nombre) <= 120),
    pais                       CHAR(2) NOT NULL REFERENCES pais(codigo),
    moneda                     VARCHAR(4) NOT NULL REFERENCES moneda(codigo),
    relacion                   TEXT CHECK (relacion IN ('familia','amigo','trabajo','otro')),
    metodo                     TEXT NOT NULL CHECK (metodo IN ('billetera','cuenta_bancaria','qr')),
    identificador_enmascarado  TEXT NOT NULL CHECK (length(identificador_enmascarado) <= 40),
    identificador_hash         CHAR(64) NOT NULL,
    fecha_alta                 TIMESTAMPTZ NOT NULL DEFAULT now(),
    estado                     TEXT NOT NULL DEFAULT 'activo' CHECK (estado IN ('activo','bloqueado','reportado')),
    creado_en                  TIMESTAMPTZ NOT NULL DEFAULT now(),
    actualizado_en             TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_destinatario_usuario_alta ON destinatario (usuario_id, fecha_alta);
CREATE INDEX IF NOT EXISTS ix_destinatario_hash ON destinatario (identificador_hash);

CREATE TABLE IF NOT EXISTS preferencia (
    usuario_id               UUID PRIMARY KEY REFERENCES usuario(id),
    ocultar_montos_telegram  BOOLEAN NOT NULL DEFAULT false,
    umbral_alerta_usd        NUMERIC(20,6) CHECK (umbral_alerta_usd > 0),
    idioma                   VARCHAR(5) NOT NULL DEFAULT 'es'
);
COMMIT;
