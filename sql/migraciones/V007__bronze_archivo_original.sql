-- Bronze guarda el archivo ORIGINAL (bytes exactos, ~1.7 MB el Excel) durante la retención,
-- y las filas en JSONB solo del último archivo de cada fuente.
-- Motivo (medido el 2026-12-10): un Excel en filas JSONB ocupa ~25 MB; guardar 3 días
-- de filas (~300 MB) pondría en riesgo el plan gratis. Con el original: ~20 MB.
-- Cualquier archivo retenido se puede reprocesar desde estos bytes.

ALTER TABLE bronze.archivo ADD COLUMN contenido bytea;

COMMENT ON COLUMN bronze.archivo.contenido IS
    'Bytes exactos descargados (Excel o JSON de ArcGIS). Permite reprocesar sin volver a descargar.';
COMMENT ON TABLE bronze.precios_raw IS
    'Filas del ÚLTIMO Excel cargado, consultables con SQL. Los anteriores se conservan como archivo original en bronze.archivo.';
