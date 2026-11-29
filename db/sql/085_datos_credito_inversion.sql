-- 085_datos_credito_inversion.sql: datos de referencia de crédito e inversiones
-- (docs/PLAN_CREDITO_E_INVERSIONES.md §5.3, §6.1 y §10).
--
-- TODOS SON VALORES DE REFERENCIA PARA LA SIMULACIÓN, no cotizaciones vigentes ni asesoramiento legal o
-- tributario. La columna "fuente" dice de dónde sale cada parámetro; antes de un piloto se validan por país.
-- Idempotente: ON CONFLICT DO NOTHING (para cambiar una tarifa se agrega otra con un vigente_desde nuevo).
BEGIN;
SET search_path = mandale, public;

-- ---------------------------------------------------------------------------
-- Parámetros por país de residencia
-- ---------------------------------------------------------------------------
INSERT INTO parametro_pais_credito
    (pais, iva_interes, impuesto_desembolso, tope_tea, dias_arrepentimiento, factor_punitorio, fuente) VALUES
    ('AR', 0.21,    0,       NULL, 10, 0.50,
     'IVA 21 % sobre intereses de préstamos a consumidores; arrepentimiento de 10 días (Ley 24.240, art. 34); punitorio hasta 50 % del compensatorio. Referencia.'),
    ('CO', 0,       0.004,   0.25,  5, 0.05,
     'GMF 4 × 1000 al desembolso; tope = tasa de usura de la Superfinanciera (valor de referencia, se actualiza cada mes); retracto de 5 días hábiles. Referencia.'),
    ('BO', 0,       0.003,   NULL,  0, 0.30,
     'ITF 0,30 % sobre operaciones en moneda extranjera. Referencia, a validar.'),
    ('PE', 0,       0.00005, NULL,  0, 0.30,
     'ITF 0,005 %. Referencia, a validar.'),
    ('BR', 0,       0.0038,  NULL,  7, 0.30,
     'IOF simplificado al 0,38 % fijo; arrepentimiento de 7 días (CDC, art. 49). Referencia, a validar.'),
    ('CL', 0,       0.008,   NULL,  0, 0.30,
     'Impuesto de timbres y estampillas con tope del 0,8 %. Referencia, a validar.')
ON CONFLICT (pais) DO NOTHING;

-- ---------------------------------------------------------------------------
-- Tarifas por producto, categoría y moneda (vigentes desde el inicio de la serie de datos)
-- USD: para quien tiene ingresos verificados en USD. ARS y COP: para ingresos en moneda local.
-- COP sin comisión de otorgamiento: en Colombia las comisiones cuentan para el tope de usura (el seguro y el GMF no).
-- Constructor: garantizado con ahorro en USD, para categoría D.
-- ---------------------------------------------------------------------------
INSERT INTO tarifa_credito (producto, categoria, moneda, tna, comision_otorgamiento, seguro_mensual,
                            monto_min, monto_max, plazo_min_meses, plazo_max_meses, garantia, vigente_desde) VALUES
    ('personal',    'A', 'USD', 0.24, 0.015, 0.0008,      50,     3000, 3, 18, NULL, '2025-11-01T00:00:00Z'),
    ('personal',    'B', 'USD', 0.32, 0.020, 0.0008,      50,     2000, 3, 12, NULL, '2025-11-01T00:00:00Z'),
    ('personal',    'C', 'USD', 0.45, 0.025, 0.0010,      50,      800, 3,  9, NULL, '2025-11-01T00:00:00Z'),
    ('personal',    'A', 'ARS', 0.55, 0.020, 0.0008,   50000,  4000000, 3, 18, NULL, '2025-11-01T00:00:00Z'),
    ('personal',    'B', 'ARS', 0.65, 0.025, 0.0008,   50000,  2500000, 3, 12, NULL, '2025-11-01T00:00:00Z'),
    ('personal',    'C', 'ARS', 0.80, 0.030, 0.0010,   50000,  1000000, 3,  9, NULL, '2025-11-01T00:00:00Z'),
    ('personal',    'A', 'COP', 0.18, 0,     0.0008,  200000, 12000000, 3, 24, NULL, '2025-11-01T00:00:00Z'),
    ('personal',    'B', 'COP', 0.20, 0,     0.0008,  200000,  8000000, 3, 18, NULL, '2025-11-01T00:00:00Z'),
    ('personal',    'C', 'COP', 0.22, 0,     0.0010,  200000,  3000000, 3, 12, NULL, '2025-11-01T00:00:00Z'),
    ('constructor', 'D', 'USD', 0.12, 0,     0.0008,      20,     1000, 3,  6, 0.90, '2025-11-01T00:00:00Z')
ON CONFLICT (producto, categoria, moneda, vigente_desde) DO NOTHING;

-- ---------------------------------------------------------------------------
-- Fondos simulados (nombres propios). Su valor cuota sigue la variación real de su categoría en
-- ArgentinaDatos (ml/calibrar_fondos.py); los honorarios ya están descontados del valor cuota.
-- ---------------------------------------------------------------------------
INSERT INTO fondo (codigo, nombre, tipo, moneda, riesgo, perfil_minimo, honorarios_anual, comision_suscripcion,
                   comision_rescate, dias_rescate_penalizado, dias_liquidacion, hora_corte, zona_horaria, minimo,
                   categoria_referencia, descripcion) VALUES
    ('liquidez_usd', 'Mándale Liquidez USD', 'mercado_dinero', 'USD', 1, 'conservador', 0.010, 0, 0, 0, 0,
     '15:00', 'America/Argentina/Buenos_Aires', 1, 'liquidez_usd',
     'Dólares disponibles en el día. Rinde poco y casi no varía: para el ahorro de corto plazo y la garantía del crédito constructor.'),
    ('renta_fija_usd', 'Mándale Renta Fija Dólar', 'renta_fija', 'USD', 3, 'moderado', 0.015, 0, 0.005, 30, 1,
     '15:00', 'America/Argentina/Buenos_Aires', 10, 'renta_fija_usd',
     'Bonos y obligaciones en dólares. Puede bajar en el corto plazo; pensado para 6 meses o más.'),
    ('acciones_ar_usd', 'Mándale Acciones Argentina', 'renta_variable', 'USD', 5, 'agresivo', 0.030, 0, 0.010, 90, 2,
     '15:00', 'America/Argentina/Buenos_Aires', 20, 'acciones_ar_usd',
     'Acciones argentinas, valuadas en dólares. Sube y baja mucho: solo para plata que no vas a necesitar en años.')
ON CONFLICT (codigo) DO NOTHING;

COMMIT;
