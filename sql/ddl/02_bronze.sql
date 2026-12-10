-- Archivos recibidos: un hash solo se carga una vez (idempotencia).
CREATE TABLE IF NOT EXISTS bronze.archivo (
    archivo_hash    text PRIMARY KEY,           -- SHA-256 del contenido
    fuente          text        NOT NULL CHECK (fuente IN ('precios', 'grifos')),
    url             text        NOT NULL,
    tamano_bytes    bigint      NOT NULL,
    modificado_en   timestamptz,                -- cabecera Last-Modified del servidor
    corrida_id      bigint      NOT NULL REFERENCES ops.corrida (corrida_id),
    cargado_en      timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE bronze.archivo IS 'Linaje: qué archivo, de qué URL y en qué corrida entró cada dato.';

-- Excel SCOP tal cual: todo como texto para no perder nada al leer.
CREATE TABLE IF NOT EXISTS bronze.precios_raw (
    archivo_hash         text NOT NULL REFERENCES bronze.archivo (archivo_hash) ON DELETE CASCADE,
    fila                 integer NOT NULL,      -- número de fila en el Excel
    nro_registro         text,
    ruc                  text,
    razon                text,
    departamento         text,
    provincia            text,
    distrito             text,
    direccion            text,
    fcha_registro        text,
    cod_producto         text,
    producto             text,
    precio_venta         text,
    unidad               text,
    codigo_osinerg       text,
    actividad            text,
    cod_actividad        text,
    marca                text,
    ult_precio_dif_cero  text,
    producto_activo      text,
    PRIMARY KEY (archivo_hash, fila)
);
COMMENT ON TABLE bronze.precios_raw IS 'Copia fiel de Ultimos-Precios-Registrados-EVPC.xlsx. Retención: últimos 3 días, para cuidar el plan gratis.';

-- Puntos de ArcGIS (capas 35 y 36) tal cual.
CREATE TABLE IF NOT EXISTS bronze.grifos_raw (
    archivo_hash  text    NOT NULL REFERENCES bronze.archivo (archivo_hash) ON DELETE CASCADE,
    capa          smallint NOT NULL CHECK (capa IN (35, 36)),
    objectid      integer NOT NULL,
    n             text,                          -- = NRO_REGISTRO del Excel
    ruc           text,                          -- vacío en la capa 36
    actividad     text,
    departamento  text,
    provincia     text,
    distrito      text,
    direccion     text,
    lon           double precision,
    lat           double precision,
    PRIMARY KEY (archivo_hash, capa, objectid)
);
COMMENT ON TABLE bronze.grifos_raw IS 'Servicio ArcGIS de Osinergmin, capas 35 (Grifo y EESS) y 36 (Gasocentro y EVP GNV).';
