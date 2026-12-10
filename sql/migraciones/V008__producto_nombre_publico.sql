-- Nombres que entiende el usuario final, separados del nombre técnico de Osinergmin.
-- Así la web no tiene nombres escritos a mano: cambiar un nombre = una migración.

ALTER TABLE silver.producto
    ADD COLUMN nombre_publico text,
    ADD COLUMN grupo          text,
    ADD COLUMN orden          smallint;

UPDATE silver.producto AS p SET nombre_publico = v.nombre, grupo = v.grupo, orden = v.orden
FROM (VALUES
    ('126', 'Gasohol regular',            'Gasolinas', 1),
    ('127', 'Gasohol premium',            'Gasolinas', 2),
    ('124', 'Gasolina regular',           'Gasolinas', 3),
    ('125', 'Gasolina premium',           'Gasolinas', 4),
    ('06',  'Gasolina 84',                'Gasolinas', 5),
    ('40',  'Diésel B5',                  'Diésel',    10),
    ('69',  'Diésel 2',                   'Diésel',    11),
    ('39',  'Diésel B5 (alto azufre)',    'Diésel',    12),
    ('60',  'Diésel 2 (alto azufre)',     'Diésel',    13),
    ('49',  'GLP vehicular',             'Gas',       20),
    ('131', 'GNV (gas natural)',          'Gas',       21),
    ('129', 'GNL (gas natural licuado)',  'Gas',       22)
) AS v (cod, nombre, grupo, orden)
WHERE p.cod_producto = v.cod;

ALTER TABLE silver.producto
    ALTER COLUMN nombre_publico SET NOT NULL,
    ALTER COLUMN grupo SET NOT NULL,
    ALTER COLUMN orden SET NOT NULL;

COMMENT ON COLUMN silver.producto.nombre_publico IS 'Nombre que se muestra en la web (lenguaje común).';
COMMENT ON COLUMN silver.producto.grupo IS 'Agrupación para el selector: Gasolinas, Diésel, Gas.';
