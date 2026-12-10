-- Historial: solo guarda una fila cuando el precio CAMBIA (cuida el plan gratis).
CREATE TABLE IF NOT EXISTS gold.precio_historial (
    codigo_osinerg  text NOT NULL,
    cod_producto    text NOT NULL,
    precio          numeric(8,2) NOT NULL,
    vigente_desde   timestamptz NOT NULL,         -- fecha_registro informada por el grifo
    detectado_en    timestamptz NOT NULL DEFAULT now(),
    corrida_id      bigint NOT NULL REFERENCES ops.corrida (corrida_id),
    PRIMARY KEY (codigo_osinerg, cod_producto, vigente_desde)   -- regla 8: repetir no duplica
);
COMMENT ON TABLE gold.precio_historial IS 'Serie real de cambios de precio por grifo, acumulada desde el 2026-12-10. Base de las Entregas 2 y 3.';

-- Vista de consumo: lo que se exporta a JSON para la web.
CREATE OR REPLACE VIEW gold.precio_vigente AS
SELECT
    g.codigo_osinerg,
    g.razon_social,
    g.marca,
    g.distrito,
    g.provincia,
    g.direccion,
    g.lat,
    g.lon,
    p.cod_producto,
    pr.nombre  AS producto,
    pr.unidad,
    p.precio,
    p.fecha_registro,
    (current_date - p.fecha_registro::date)       AS dias_antiguedad,
    (current_date - p.fecha_registro::date) > 15  AS precio_antiguo   -- umbral propuesto: 15 días
FROM silver.precio   p
JOIN silver.grifo    g  USING (codigo_osinerg)
JOIN silver.producto pr USING (cod_producto)
WHERE g.lat IS NOT NULL;
COMMENT ON VIEW gold.precio_vigente IS 'Precio vigente con ubicación. El semáforo se calcula en el navegador según el radio elegido.';
