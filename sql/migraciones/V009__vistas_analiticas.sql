-- Vistas analíticas con FUNCIONES DE VENTANA (LAG, RANK, PERCENT_RANK, MIN/AVG/COUNT OVER).
-- Solo lectura: no guardan datos, se calculan al consultarlas.

-- 1) Cada cambio de precio frente al anterior del mismo grifo y producto.
--    LAG() mira la fila anterior dentro de la "ventana" (grifo + producto, ordenada por fecha).
CREATE VIEW gold.variacion_precio AS
SELECT
    h.codigo_osinerg,
    h.cod_producto,
    pr.nombre_publico                                        AS producto,
    h.vigente_desde,
    h.precio,
    LAG(h.precio) OVER w                                     AS precio_anterior,
    h.precio - LAG(h.precio) OVER w                          AS variacion,
    ROUND(100 * (h.precio - LAG(h.precio) OVER w)
          / NULLIF(LAG(h.precio) OVER w, 0), 2)              AS variacion_pct,
    h.vigente_desde::date - (LAG(h.vigente_desde) OVER w)::date AS dias_desde_cambio_anterior,
    ROW_NUMBER() OVER (PARTITION BY h.codigo_osinerg, h.cod_producto
                       ORDER BY h.vigente_desde DESC) = 1   AS es_el_ultimo
FROM gold.precio_historial h
JOIN silver.producto pr USING (cod_producto)
WINDOW w AS (PARTITION BY h.codigo_osinerg, h.cod_producto ORDER BY h.vigente_desde);

COMMENT ON VIEW gold.variacion_precio IS
  'Subidas y bajadas de precio por grifo y producto (LAG). variacion es NULL en el primer precio conocido.';

-- 2) Puesto de cada grifo dentro de su distrito, por producto (solo precios actualizados).
CREATE VIEW gold.ranking_distrito AS
SELECT
    v.distrito,
    v.cod_producto,
    pr.nombre_publico                                                 AS producto,
    v.codigo_osinerg,
    v.razon_social,
    v.direccion,
    v.precio,
    RANK()         OVER d                                             AS puesto,        -- empates comparten puesto
    COUNT(*)       OVER (PARTITION BY v.distrito, v.cod_producto)     AS grifos_en_distrito,
    ROUND(PERCENT_RANK() OVER d :: numeric, 2)                        AS percentil,     -- 0 = el más barato
    v.precio - MIN(v.precio) OVER (PARTITION BY v.distrito, v.cod_producto) AS sobre_el_mas_barato,
    ROUND(AVG(v.precio) OVER (PARTITION BY v.distrito, v.cod_producto), 2)  AS promedio_distrito
FROM gold.precio_vigente v
JOIN silver.producto pr USING (cod_producto)
WHERE NOT v.precio_antiguo
WINDOW d AS (PARTITION BY v.distrito, v.cod_producto ORDER BY v.precio);

COMMENT ON VIEW gold.ranking_distrito IS
  'Ranking de precio por distrito y producto (RANK, PERCENT_RANK). Excluye precios con más de 15 días.';

-- 3) Monitoreo: cada corrida comparada con la anterior de la misma fuente.
CREATE VIEW ops.monitoreo_corrida AS
SELECT
    c.corrida_id,
    c.fuente,
    c.estado,
    c.inicio AT TIME ZONE 'America/Lima'                          AS inicio_lima,
    ROUND(EXTRACT(epoch FROM c.fin - c.inicio)::numeric, 1)       AS segundos,
    c.filas_leidas,
    LAG(c.filas_leidas) OVER f                                    AS filas_leidas_anterior,
    ROUND(100.0 * c.filas_leidas / NULLIF(LAG(c.filas_leidas) OVER f, 0) - 100, 1) AS cambio_filas_pct,
    c.filas_cargadas,
    c.filas_rechazadas,
    c.inicio - LAG(c.inicio) OVER f                               AS desde_corrida_anterior,
    c.github_run_id,
    c.mensaje_error
FROM ops.corrida c
WINDOW f AS (PARTITION BY c.fuente ORDER BY c.corrida_id);

COMMENT ON VIEW ops.monitoreo_corrida IS
  'Bitácora con comparación contra la corrida anterior (LAG): detecta caídas de filas y huecos en la programación.';
