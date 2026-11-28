-- 010_referencia.sql: tablas de referencia (docs/modelo_datos.md §3.1).
-- Orden por claves foráneas: moneda -> pais -> categoria -> comercio -> tasa_cambio.
-- Los datos de pais, moneda y categoria se insertan en 080_datos_referencia.sql (Hito 6).
BEGIN;
SET search_path = mandale, public;

CREATE TABLE IF NOT EXISTS moneda (
    codigo      VARCHAR(4)  NOT NULL,
    nombre      VARCHAR(50) NOT NULL,
    decimales   SMALLINT    NOT NULL,
    es_digital  BOOLEAN     NOT NULL,
    CONSTRAINT pk_moneda PRIMARY KEY (codigo),
    -- ISO 4217 (3 letras) o código interno de hasta 4 (USDT)
    CONSTRAINT ck_moneda_codigo    CHECK (codigo ~ '^[A-Z]{3,4}$'),
    CONSTRAINT ck_moneda_decimales CHECK (decimales BETWEEN 0 AND 6)
);

CREATE TABLE IF NOT EXISTS pais (
    codigo        CHAR(2)     NOT NULL,
    nombre        VARCHAR(80) NOT NULL,
    moneda_local  VARCHAR(4)  NOT NULL,
    activo        BOOLEAN     NOT NULL,
    CONSTRAINT pk_pais PRIMARY KEY (codigo),
    CONSTRAINT fk_pais_moneda FOREIGN KEY (moneda_local) REFERENCES moneda (codigo),
    -- ISO 3166-1 alfa-2
    CONSTRAINT ck_pais_codigo CHECK (codigo ~ '^[A-Z]{2}$')
);

CREATE TABLE IF NOT EXISTS categoria (
    codigo  VARCHAR(30) NOT NULL,
    nombre  VARCHAR(50) NOT NULL,
    CONSTRAINT pk_categoria PRIMARY KEY (codigo),
    CONSTRAINT ck_categoria_codigo CHECK (codigo ~ '^[a-z_]+$')
);

CREATE TABLE IF NOT EXISTS comercio (
    id              UUID         NOT NULL DEFAULT gen_random_uuid(),
    nombre          VARCHAR(120) NOT NULL,
    categoria       VARCHAR(30)  NOT NULL,
    pais            CHAR(2),
    es_suscripcion  BOOLEAN      NOT NULL,
    CONSTRAINT pk_comercio PRIMARY KEY (id),
    CONSTRAINT fk_comercio_categoria FOREIGN KEY (categoria) REFERENCES categoria (codigo),
    CONSTRAINT fk_comercio_pais      FOREIGN KEY (pais)      REFERENCES pais (codigo)
);

CREATE TABLE IF NOT EXISTS tasa_cambio (
    id                BIGINT GENERATED ALWAYS AS IDENTITY,
    moneda            VARCHAR(4)    NOT NULL,
    unidades_por_usd  NUMERIC(20,6) NOT NULL,
    vigente_desde     TIMESTAMPTZ   NOT NULL,
    fuente            VARCHAR(30)   NOT NULL,
    CONSTRAINT pk_tasa_cambio PRIMARY KEY (id),
    CONSTRAINT fk_tasa_cambio_moneda FOREIGN KEY (moneda) REFERENCES moneda (codigo),
    CONSTRAINT uq_tasa_cambio_moneda_vigente UNIQUE (moneda, vigente_desde),
    CONSTRAINT ck_tasa_cambio_positiva CHECK (unidades_por_usd > 0)
);

-- Buscar la tasa vigente en una fecha
CREATE INDEX IF NOT EXISTS ix_tasa_cambio_moneda_vigente
    ON tasa_cambio (moneda, vigente_desde DESC);

COMMIT;
