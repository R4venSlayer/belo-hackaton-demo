-- Referencia: moneda, pais, categoria, comercio, tasa_cambio (docs/modelo_datos.md §3.1)
BEGIN;
SET search_path = mandale, public;

CREATE TABLE IF NOT EXISTS moneda (
    codigo      VARCHAR(4) PRIMARY KEY,
    nombre      TEXT NOT NULL CHECK (length(nombre) <= 50),
    decimales   SMALLINT NOT NULL CHECK (decimales BETWEEN 0 AND 6),
    es_digital  BOOLEAN NOT NULL DEFAULT false
);

CREATE TABLE IF NOT EXISTS pais (
    codigo        CHAR(2) PRIMARY KEY,
    nombre        TEXT NOT NULL CHECK (length(nombre) <= 80),
    moneda_local  VARCHAR(4) NOT NULL REFERENCES moneda(codigo),
    activo        BOOLEAN NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS categoria (
    codigo  VARCHAR(30) PRIMARY KEY,
    nombre  TEXT NOT NULL CHECK (length(nombre) <= 50)
);

CREATE TABLE IF NOT EXISTS comercio (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    nombre          TEXT NOT NULL CHECK (length(nombre) <= 120),
    categoria       VARCHAR(30) NOT NULL REFERENCES categoria(codigo),
    pais            CHAR(2) REFERENCES pais(codigo),
    es_suscripcion  BOOLEAN NOT NULL DEFAULT false
);

CREATE TABLE IF NOT EXISTS tasa_cambio (
    id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    moneda            VARCHAR(4) NOT NULL REFERENCES moneda(codigo),
    unidades_por_usd  NUMERIC(20,6) NOT NULL CHECK (unidades_por_usd > 0),
    vigente_desde     TIMESTAMPTZ NOT NULL,
    fuente            TEXT NOT NULL CHECK (length(fuente) <= 30),
    CONSTRAINT uq_tasa_moneda_desde UNIQUE (moneda, vigente_desde)
);
CREATE INDEX IF NOT EXISTS ix_tasa_moneda_desde ON tasa_cambio (moneda, vigente_desde DESC);
COMMIT;
