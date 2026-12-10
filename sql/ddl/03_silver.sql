-- Catálogo de productos: define qué es válido (reglas 2 y 3 de calidad).
CREATE TABLE IF NOT EXISTS silver.producto (
    cod_producto  text PRIMARY KEY,
    nombre        text    NOT NULL,
    unidad        text    NOT NULL,               -- Galones, Metros Cúbicos, Kilogramos
    precio_min    numeric(8,2) NOT NULL,          -- rango válido; se fija con los datos
    precio_max    numeric(8,2) NOT NULL,
    CHECK (precio_min > 0 AND precio_max > precio_min)
);
COMMENT ON TABLE silver.producto IS 'Productos reconocidos y su rango de precio aceptable (S/ por unidad).';

-- Un grifo por código Osinergmin, con coordenadas.
CREATE TABLE IF NOT EXISTS silver.grifo (
    codigo_osinerg  text PRIMARY KEY,
    nro_registro    text NOT NULL,                -- registro vigente más reciente
    ruc             text,
    razon_social    text,
    marca           text,
    actividad       text,
    departamento    text NOT NULL,
    provincia       text NOT NULL,
    distrito        text NOT NULL,
    direccion       text,
    lat             double precision CHECK (lat BETWEEN -18.4 AND 0),     -- dentro del Perú
    lon             double precision CHECK (lon BETWEEN -81.4 AND -68.6),
    capa_gis        smallint,
    metodo_cruce    text NOT NULL
                    CHECK (metodo_cruce IN ('nro_registro', 'codigo_osinerg', 'ruc_dir_normalizada', 'sin_cruce')),
    actualizado_en  timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE silver.grifo IS 'Grifos de todo el Perú. Sin coordenadas si metodo_cruce = sin_cruce (no se inventan).';
COMMENT ON COLUMN silver.grifo.metodo_cruce IS 'Cómo se obtuvo la ubicación desde ArcGIS. Medido el 2026-12-10: 94.3 % nro_registro, 5.1 % codigo_osinerg.';

-- Último precio limpio por grifo y producto (se reemplaza en cada corrida).
CREATE TABLE IF NOT EXISTS silver.precio (
    codigo_osinerg  text NOT NULL REFERENCES silver.grifo (codigo_osinerg),
    cod_producto    text NOT NULL REFERENCES silver.producto (cod_producto),
    precio          numeric(8,2) NOT NULL CHECK (precio > 0),
    fecha_registro  timestamptz NOT NULL,
    archivo_hash    text NOT NULL,                -- linaje hacia bronze
    PRIMARY KEY (codigo_osinerg, cod_producto)    -- regla 4: sin duplicados
);
COMMENT ON TABLE silver.precio IS 'Precio vigente validado. fecha_registro la informa el grifo a Osinergmin.';

-- Filas rechazadas por las reglas de calidad, con el motivo.
CREATE TABLE IF NOT EXISTS silver.cuarentena (
    cuarentena_id  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    corrida_id     bigint NOT NULL REFERENCES ops.corrida (corrida_id),
    origen         text   NOT NULL CHECK (origen IN ('precio', 'grifo')),
    regla          text   NOT NULL,
    detalle        text,
    registro       jsonb  NOT NULL,               -- la fila original completa
    detectado_en   timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE silver.cuarentena IS 'Datos apartados: no se borran, se pueden revisar y explicar.';
