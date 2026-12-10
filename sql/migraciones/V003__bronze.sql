-- BRONZE: copia fiel de las fuentes.
-- Cada fila se guarda como JSONB (esquema flexible): si Osinergmin agrega o renombra
-- columnas, nada se pierde y no hace falta cambiar esta tabla. El contrato de columnas
-- se valida en quality.py, no aquí.

-- Archivos recibidos: un hash solo se carga una vez (idempotencia).
CREATE TABLE bronze.archivo (
    archivo_hash    text PRIMARY KEY,           -- SHA-256 del contenido
    fuente          text        NOT NULL,       -- 'precios', 'grifos', ... (abierto a nuevas fuentes)
    url             text        NOT NULL,
    tamano_bytes    bigint      NOT NULL,
    filas           integer     NOT NULL,
    modificado_en   timestamptz,                -- cabecera Last-Modified del servidor
    corrida_id      bigint      NOT NULL REFERENCES ops.corrida (corrida_id),
    cargado_en      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON bronze.archivo (fuente, cargado_en DESC);
COMMENT ON TABLE bronze.archivo IS 'Linaje: qué archivo, de qué URL y en qué corrida entró cada dato.';

-- Excel SCOP: una fila del Excel = una fila aquí, con todas sus columnas en "datos".
CREATE TABLE bronze.precios_raw (
    archivo_hash  text    NOT NULL REFERENCES bronze.archivo (archivo_hash) ON DELETE CASCADE,
    fila          integer NOT NULL,             -- número de fila en el Excel
    datos         jsonb   NOT NULL,             -- {"nro_registro": "...", "precio_venta": "...", ...}
    PRIMARY KEY (archivo_hash, fila)
);
COMMENT ON TABLE bronze.precios_raw IS 'Copia fiel de Ultimos-Precios-Registrados-EVPC.xlsx (valores como texto). Retención configurable.';

-- ArcGIS capas 35 y 36: un punto = una fila.
CREATE TABLE bronze.grifos_raw (
    archivo_hash  text     NOT NULL REFERENCES bronze.archivo (archivo_hash) ON DELETE CASCADE,
    capa          smallint NOT NULL,
    objectid      integer  NOT NULL,
    datos         jsonb    NOT NULL,            -- atributos + lat/lon
    PRIMARY KEY (archivo_hash, capa, objectid)
);
COMMENT ON TABLE bronze.grifos_raw IS 'Servicio ArcGIS de Osinergmin: capa 35 (Grifo y EESS) y 36 (Gasocentro y EVP GNV).';
