-- 020_cuentas.sql: usuarios y cuentas (docs/modelo_datos.md §3.2 y §3.5 PREFERENCIA).
-- usuario.auth_user_id referencia public.auth_user, que crea Django con "migrate";
-- por eso el contenedor app ejecuta migrate ANTES que crear_bd.py (db/PLAN.md, Hito 10).
-- creado_en / actualizado_en: en usuario, cuenta, destinatario y preferencia (fn_actualizado_en, Hito 4).
BEGIN;
SET search_path = mandale, public;

CREATE TABLE IF NOT EXISTS usuario (
    id               UUID         NOT NULL DEFAULT gen_random_uuid(),
    auth_user_id     INTEGER,
    email            VARCHAR(254) NOT NULL,
    nombre           VARCHAR(120) NOT NULL,
    pais_residencia  CHAR(2)      NOT NULL,
    segmento         VARCHAR(20)  NOT NULL,
    fecha_registro   TIMESTAMPTZ  NOT NULL,
    estado           VARCHAR(20)  NOT NULL,
    creado_en        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    actualizado_en   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT pk_usuario PRIMARY KEY (id),
    CONSTRAINT uq_usuario_auth_user UNIQUE (auth_user_id),
    CONSTRAINT uq_usuario_email UNIQUE (email),
    CONSTRAINT fk_usuario_auth_user FOREIGN KEY (auth_user_id)
        REFERENCES public.auth_user (id) ON DELETE SET NULL,
    CONSTRAINT fk_usuario_pais FOREIGN KEY (pais_residencia) REFERENCES pais (codigo),
    CONSTRAINT ck_usuario_email_minusculas CHECK (email = lower(email)),
    CONSTRAINT ck_usuario_segmento CHECK (segmento IN ('migrante', 'freelancer', 'familia')),
    CONSTRAINT ck_usuario_estado   CHECK (estado IN ('activo', 'bloqueado', 'cerrado'))
);

CREATE TABLE IF NOT EXISTS cuenta (
    id              UUID          NOT NULL DEFAULT gen_random_uuid(),
    usuario_id      UUID          NOT NULL,
    moneda          VARCHAR(4)    NOT NULL,
    tipo            VARCHAR(20)   NOT NULL,
    saldo           NUMERIC(20,6) NOT NULL DEFAULT 0,   -- caché: igual a la suma de sus asientos
    version         INTEGER       NOT NULL DEFAULT 0,   -- bloqueo optimista
    creado_en       TIMESTAMPTZ   NOT NULL DEFAULT now(),
    actualizado_en  TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT pk_cuenta PRIMARY KEY (id),
    CONSTRAINT fk_cuenta_usuario FOREIGN KEY (usuario_id) REFERENCES usuario (id),
    CONSTRAINT fk_cuenta_moneda  FOREIGN KEY (moneda)     REFERENCES moneda (codigo),
    CONSTRAINT uq_cuenta_usuario_moneda_tipo UNIQUE (usuario_id, moneda, tipo),
    CONSTRAINT ck_cuenta_tipo    CHECK (tipo IN ('principal', 'ahorro')),
    CONSTRAINT ck_cuenta_saldo   CHECK (saldo >= 0),
    CONSTRAINT ck_cuenta_version CHECK (version >= 0)
);

CREATE TABLE IF NOT EXISTS dispositivo (
    id           UUID        NOT NULL DEFAULT gen_random_uuid(),
    usuario_id   UUID        NOT NULL,
    huella_hash  CHAR(64)    NOT NULL,   -- SHA-256 del identificador del navegador, nunca el valor crudo
    etiqueta     VARCHAR(60),
    primer_uso   TIMESTAMPTZ NOT NULL,
    ultimo_uso   TIMESTAMPTZ NOT NULL,
    confiable    BOOLEAN     NOT NULL DEFAULT false,
    CONSTRAINT pk_dispositivo PRIMARY KEY (id),
    CONSTRAINT fk_dispositivo_usuario FOREIGN KEY (usuario_id) REFERENCES usuario (id),
    CONSTRAINT uq_dispositivo_usuario_huella UNIQUE (usuario_id, huella_hash),
    CONSTRAINT ck_dispositivo_huella CHECK (huella_hash ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_dispositivo_uso    CHECK (ultimo_uso >= primer_uso)
);

CREATE TABLE IF NOT EXISTS destinatario (
    id                         UUID         NOT NULL DEFAULT gen_random_uuid(),
    usuario_id                 UUID         NOT NULL,   -- dueño de la libreta
    nombre                     VARCHAR(120) NOT NULL,   -- como lo ve la persona ("Mamá")
    pais                       CHAR(2)      NOT NULL,
    moneda                     VARCHAR(4)   NOT NULL,   -- moneda en la que recibe
    relacion                   VARCHAR(20),
    metodo                     VARCHAR(20)  NOT NULL,
    identificador_enmascarado  VARCHAR(40)  NOT NULL,   -- "•••• 4821"
    identificador_hash         CHAR(64)     NOT NULL,   -- detectar la misma cuenta en varios usuarios
    fecha_alta                 TIMESTAMPTZ  NOT NULL,   -- regla R2
    estado                     VARCHAR(20)  NOT NULL,
    creado_en                  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    actualizado_en             TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT pk_destinatario PRIMARY KEY (id),
    CONSTRAINT fk_destinatario_usuario FOREIGN KEY (usuario_id) REFERENCES usuario (id),
    CONSTRAINT fk_destinatario_pais    FOREIGN KEY (pais)       REFERENCES pais (codigo),
    CONSTRAINT fk_destinatario_moneda  FOREIGN KEY (moneda)     REFERENCES moneda (codigo),
    CONSTRAINT ck_destinatario_relacion CHECK (relacion IN ('familia', 'amigo', 'trabajo', 'otro')),
    CONSTRAINT ck_destinatario_metodo   CHECK (metodo IN ('billetera', 'cuenta_bancaria', 'qr')),
    CONSTRAINT ck_destinatario_estado   CHECK (estado IN ('activo', 'bloqueado', 'reportado')),
    CONSTRAINT ck_destinatario_hash     CHECK (identificador_hash ~ '^[0-9a-f]{64}$')
);

CREATE INDEX IF NOT EXISTS ix_destinatario_usuario_alta ON destinatario (usuario_id, fecha_alta);
CREATE INDEX IF NOT EXISTS ix_destinatario_hash         ON destinatario (identificador_hash);

CREATE TABLE IF NOT EXISTS preferencia (
    usuario_id               UUID          NOT NULL,   -- 1 a 1 con usuario
    ocultar_montos_telegram  BOOLEAN       NOT NULL DEFAULT false,
    umbral_alerta_usd        NUMERIC(20,6),
    idioma                   VARCHAR(5)    NOT NULL DEFAULT 'es',
    CONSTRAINT pk_preferencia PRIMARY KEY (usuario_id),
    CONSTRAINT fk_preferencia_usuario FOREIGN KEY (usuario_id) REFERENCES usuario (id),
    CONSTRAINT ck_preferencia_umbral CHECK (umbral_alerta_usd > 0)
);

-- Fechas de auditoría de preferencia (docs/DECISIONES.md D7). Con ADD COLUMN IF NOT EXISTS
-- para que una base ya creada las reciba al volver a correr crear_bd.py.
ALTER TABLE preferencia ADD COLUMN IF NOT EXISTS creado_en      TIMESTAMPTZ NOT NULL DEFAULT now();
ALTER TABLE preferencia ADD COLUMN IF NOT EXISTS actualizado_en TIMESTAMPTZ NOT NULL DEFAULT now();

COMMIT;
