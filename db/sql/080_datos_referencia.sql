-- 080_datos_referencia.sql: países, monedas y categorías (db/PLAN.md, Hito 6).
-- Valores idénticos a ml/data/semilla/{moneda,pais,categoria}.csv: cargar_csv.py (Hito 7) también
-- los inserta con ON CONFLICT DO NOTHING, así que ambos caminos dejan los mismos datos.
-- Idempotente: ejecutarlo varias veces no duplica ni modifica nada (salvo la corrección de COP, abajo).
-- Comercios y tasas de cambio vienen solo de los CSV del generador.
BEGIN;
SET search_path = mandale, public;

-- moneda antes que pais (pais.moneda_local es FK)
INSERT INTO moneda (codigo, nombre, decimales, es_digital) VALUES
    ('USD',  'Dólar estadounidense',   2, false),
    ('USDT', 'Tether (dólar digital)', 6, true),
    ('ARS',  'Peso argentino',         2, false),
    ('BOB',  'Boliviano',              2, false),
    ('BRL',  'Real brasileño',         2, false),
    ('CLP',  'Peso chileno',           0, false),
    ('COP',  'Peso colombiano',        0, false),
    ('PEN',  'Sol peruano',            2, false)
ON CONFLICT (codigo) DO NOTHING;

-- Corrección del 29-11-2026: COP en pesos enteros, como CLP y como el backend (apps/envios/dominio/paises.py).
-- Una base creada antes tenía 2; ON CONFLICT DO NOTHING no la corrige, así que se actualiza aparte (idempotente).
UPDATE moneda SET decimales = 0 WHERE codigo = 'COP' AND decimales <> 0;

INSERT INTO pais (codigo, nombre, moneda_local, activo) VALUES
    ('AR', 'Argentina', 'ARS', true),
    ('BO', 'Bolivia',   'BOB', true),
    ('BR', 'Brasil',    'BRL', true),
    ('CL', 'Chile',     'CLP', true),
    ('CO', 'Colombia',  'COP', true),
    ('PE', 'Perú',      'PEN', true)
ON CONFLICT (codigo) DO NOTHING;

INSERT INTO categoria (codigo, nombre) VALUES
    ('envios',        'Envíos'),
    ('arriendo',      'Arriendo'),
    ('servicios',     'Servicios'),
    ('compras',       'Compras'),
    ('suscripciones', 'Suscripciones'),
    ('ingresos',      'Ingresos'),
    ('conversiones',  'Conversiones'),
    ('credito',       'Crédito'),
    ('inversiones',   'Inversiones')
ON CONFLICT (codigo) DO NOTHING;

COMMIT;
