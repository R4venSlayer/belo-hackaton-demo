-- 040_riesgo.sql: riesgo y fraude (docs/modelo_datos.md §3.4).
-- La evaluación va aparte de la operación (se puede reevaluar y auditar) y la etiqueta de fraude
-- también: el backend NUNCA lee reporte_fraude para decidir un envío (solo entrenamiento y métricas).
BEGIN;
SET search_path = mandale, public;

CREATE TABLE IF NOT EXISTS evaluacion_riesgo (
    id                      UUID         NOT NULL DEFAULT gen_random_uuid(),
    operacion_id            UUID         NOT NULL,
    puntaje                 SMALLINT     NOT NULL,
    nivel                   VARCHAR(10)  NOT NULL,
    reglas_cumplidas        JSONB        NOT NULL,   -- [{"regla": "R1", "puntos": 25}, ...]
    senales_texto           JSONB        NOT NULL,   -- frases mostradas a la persona
    probabilidad_modelo     NUMERIC(5,4),            -- salida de XGBoost (R11)
    version_reglas          VARCHAR(20)  NOT NULL,   -- "reglas-v1"
    version_modelo          VARCHAR(40),             -- nombre o hash del .joblib
    perfil_snapshot         JSONB        NOT NULL,   -- promedio, umbral y conteos usados al evaluar
    senales_comportamiento  JSONB        NOT NULL,   -- {"pego_cuenta": true, "cambios_pestana": 3}
    proposito               VARCHAR(30),             -- respuesta a la pregunta del nivel medio
    decision                VARCHAR(20),
    creado_en               TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT pk_evaluacion_riesgo PRIMARY KEY (id),
    CONSTRAINT fk_evaluacion_operacion FOREIGN KEY (operacion_id) REFERENCES operacion (id),
    CONSTRAINT ck_evaluacion_puntaje CHECK (puntaje BETWEEN 0 AND 100),
    CONSTRAINT ck_evaluacion_nivel   CHECK (nivel IN ('bajo', 'medio', 'alto')),
    CONSTRAINT ck_evaluacion_probabilidad CHECK (probabilidad_modelo BETWEEN 0 AND 1),
    CONSTRAINT ck_evaluacion_proposito CHECK (proposito IN
        ('familia', 'compra', 'servicio', 'trabajo', 'inversion', 'pedido_por_mensaje')),
    CONSTRAINT ck_evaluacion_decision CHECK (decision IN ('confirmo', 'cancelo', 'espero', 'envio_parcial')),
    CONSTRAINT ck_evaluacion_json CHECK (
        jsonb_typeof(reglas_cumplidas) = 'array' AND jsonb_typeof(senales_texto) = 'array'
        AND jsonb_typeof(perfil_snapshot) = 'object' AND jsonb_typeof(senales_comportamiento) = 'object')
);

-- Métricas por nivel
CREATE INDEX IF NOT EXISTS ix_evaluacion_nivel_creado ON evaluacion_riesgo (nivel, creado_en);
-- Última evaluación de una operación (contrato §7.9; con propósito se reevalúa, §7.4)
CREATE INDEX IF NOT EXISTS ix_evaluacion_operacion    ON evaluacion_riesgo (operacion_id, creado_en DESC);

CREATE TABLE IF NOT EXISTS reporte_fraude (
    id            UUID        NOT NULL DEFAULT gen_random_uuid(),
    operacion_id  UUID        NOT NULL,
    origen        VARCHAR(20) NOT NULL,
    tipo_estafa   VARCHAR(30),
    confirmado    BOOLEAN     NOT NULL,
    creado_en     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_reporte_fraude PRIMARY KEY (id),
    CONSTRAINT fk_reporte_operacion FOREIGN KEY (operacion_id) REFERENCES operacion (id),
    CONSTRAINT ck_reporte_origen CHECK (origen IN ('sintetico', 'usuario', 'analista')),
    CONSTRAINT ck_reporte_tipo_estafa CHECK (tipo_estafa IN ('falso_familiar', 'falso_reclutador',
        'inversion_falsa', 'cuenta_tomada', 'falso_vendedor', 'falso_soporte'))
);

CREATE INDEX IF NOT EXISTS ix_reporte_operacion ON reporte_fraude (operacion_id);

COMMIT;
