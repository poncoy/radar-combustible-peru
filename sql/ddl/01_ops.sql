-- Una fila por ejecución del pipeline (GitHub Actions o manual).
CREATE TABLE IF NOT EXISTS ops.corrida (
    corrida_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fuente            text        NOT NULL CHECK (fuente IN ('precios', 'grifos')),
    inicio            timestamptz NOT NULL DEFAULT now(),
    fin               timestamptz,
    estado            text        NOT NULL DEFAULT 'en_curso'
                      CHECK (estado IN ('en_curso', 'ok', 'sin_cambios', 'fallo')),
    archivo_hash      text,               -- SHA-256 del archivo descargado
    filas_leidas      integer,
    filas_cargadas    integer,
    filas_rechazadas  integer,
    mensaje_error     text,
    github_run_id     text                -- enlace a la ejecución en Actions
);
COMMENT ON TABLE ops.corrida IS 'Bitácora de corridas: tiempos, filas y estado. Base del monitoreo y las alertas.';
COMMENT ON COLUMN ops.corrida.estado IS 'sin_cambios = el archivo tenía el mismo hash que la última carga y no se reprocesó.';

-- Resultado de cada regla de calidad en cada corrida.
CREATE TABLE IF NOT EXISTS ops.resultado_calidad (
    corrida_id       bigint  NOT NULL REFERENCES ops.corrida (corrida_id),
    regla            text    NOT NULL,     -- ej.: 'precio_en_rango'
    severidad        text    NOT NULL CHECK (severidad IN ('bloqueante', 'cuarentena', 'aviso')),
    filas_afectadas  integer NOT NULL,
    aprobada         boolean NOT NULL,
    detalle          text,
    PRIMARY KEY (corrida_id, regla)
);
COMMENT ON TABLE ops.resultado_calidad IS 'Bloqueante detiene la corrida; cuarentena aparta filas; aviso solo registra.';
