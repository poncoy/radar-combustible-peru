-- Catálogo de productos vehiculares y rango de precio aceptado (S/ por unidad).
-- Rangos fijados con el Excel del 2026-12-10 (19 747 filas, todo el Perú):
-- se cubre del percentil ~0.5 al máximo plausible; valores como S/ 2 por galón de gasolina
-- (vistos en el archivo) quedan fuera y van a cuarentena.
-- Fuera del catálogo a propósito: 52 «Cilindros de 10 Kg de GLP» (no es venta vehicular).
INSERT INTO silver.producto (cod_producto, nombre, unidad, precio_min, precio_max) VALUES
    ('06',  'GASOLINA 84',                        'Galones',        12, 35),
    ('124', 'GASOLINA REGULAR',                   'Galones',        12, 35),
    ('125', 'GASOLINA PREMIUM',                   'Galones',        12, 35),
    ('126', 'GASOHOL REGULAR',                    'Galones',        12, 35),
    ('127', 'GASOHOL PREMIUM',                    'Galones',        12, 35),
    ('39',  'DIESEL B5 UV',                       'Galones',        12, 35),
    ('40',  'Diesel B5 S-50 UV',                  'Galones',        12, 35),
    ('60',  'DIESEL 2 UV',                        'Galones',        12, 35),
    ('69',  'Diesel 2 S-50 UV',                   'Galones',        12, 35),
    ('49',  'GLP - G',                            'Galones',         5, 16),
    ('131', 'GAS NATURAL VEHICULAR COMPRIMIDO',   'Metros Cúbicos',  1,  4),
    ('129', 'GAS NATURAL VEHICULAR LICUEFACTADO', 'Kilogramos',      1,  6)
ON CONFLICT (cod_producto) DO UPDATE
    SET nombre = EXCLUDED.nombre, unidad = EXCLUDED.unidad,
        precio_min = EXCLUDED.precio_min, precio_max = EXCLUDED.precio_max;
