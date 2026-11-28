-- Riesgo y fraude: evaluacion_riesgo, reporte_fraude (§3.4)
BEGIN;
SET search_path = mandale, public;

CREATE TABLE IF NOT EXISTS evaluacion_riesgo (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    operacion_id            UUID NOT NULL REFERENCES operacion(id),
    puntaje                 SMALLINT NOT NULL CHECK (puntaje BETWEEN 0 AND 100),
    nivel                   TEXT NOT NULL CHECK (nivel IN ('bajo','medio','alto')),
    reglas_cumplidas        JSONB NOT NULL DEFAULT '[]'::jsonb,
    senales_texto           JSONB NOT NULL DEFAULT '[]'::jsonb,
    probabilidad_modelo     NUMERIC(5,4) CHECK (probabilidad_modelo BETWEEN 0 AND 1),
    version_reglas          TEXT NOT NULL CHECK (length(version_reglas) <= 20),
    version_modelo          TEXT CHECK (length(version_modelo) <= 40),
    perfil_snapshot         JSONB NOT NULL DEFAULT '{}'::jsonb,
    senales_comportamiento  JSONB NOT NULL DEFAULT '{}'::jsonb,
    proposito               TEXT CHECK (proposito IN ('familia','compra','servicio','trabajo','inversion','pedido_por_mensaje')),
    decision                TEXT CHECK (decision IN ('confirmo','cancelo','espero','envio_parcial')),
    creado_en               TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_evaluacion_nivel_creado ON evaluacion_riesgo (nivel, creado_en);
CREATE INDEX IF NOT EXISTS ix_evaluacion_operacion    ON evaluacion_riesgo (operacion_id);

CREATE TABLE IF NOT EXISTS reporte_fraude (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    operacion_id  UUID NOT NULL REFERENCES operacion(id),
    origen        TEXT NOT NULL CHECK (origen IN ('sintetico','usuario','analista')),
    tipo_estafa   TEXT CHECK (tipo_estafa IN ('falso_familiar','falso_reclutador','inversion_falsa',
                                              'cuenta_tomada','falso_vendedor','falso_soporte')),
    confirmado    BOOLEAN NOT NULL DEFAULT false,
    creado_en     TIMESTAMPTZ NOT NULL DEFAULT now()
);
COMMIT;
