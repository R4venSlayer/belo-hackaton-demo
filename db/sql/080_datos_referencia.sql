-- Datos de referencia (Hito 6). Idempotente: ON CONFLICT DO NOTHING.
BEGIN;
SET search_path = mandale, public;

INSERT INTO moneda (codigo, nombre, decimales, es_digital) VALUES
    ('USD',  'Dólar estadounidense',   2, false),
    ('USDT', 'Tether (dólar digital)', 6, true),
    ('ARS',  'Peso argentino',         2, false),
    ('BOB',  'Boliviano',              2, false),
    ('BRL',  'Real brasileño',         2, false),
    ('CLP',  'Peso chileno',           0, false),
    ('COP',  'Peso colombiano',        2, false),
    ('PEN',  'Sol peruano',            2, false)
ON CONFLICT (codigo) DO NOTHING;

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
    ('conversiones',  'Conversiones')
ON CONFLICT (codigo) DO NOTHING;
COMMIT;
