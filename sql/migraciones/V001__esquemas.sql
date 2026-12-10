-- Capas del modelo (arquitectura medallón). ops la crea el migrador antes de todo.
-- Las migraciones se aplican una sola vez, en orden (ver src/migrar.py).

CREATE SCHEMA IF NOT EXISTS ops;     -- registro de corridas y calidad
CREATE SCHEMA IF NOT EXISTS bronze;  -- dato crudo, tal como llega
CREATE SCHEMA IF NOT EXISTS silver;  -- dato limpio, tipado y cruzado
CREATE SCHEMA IF NOT EXISTS gold;    -- dato listo para consumir

COMMENT ON SCHEMA ops    IS 'Monitoreo: corridas del pipeline y resultados de reglas de calidad.';
COMMENT ON SCHEMA bronze IS 'Crudo: copia fiel de las fuentes Osinergmin, con fecha de carga y hash.';
COMMENT ON SCHEMA silver IS 'Limpio: tipos correctos, sin duplicados, grifos con coordenadas.';
COMMENT ON SCHEMA gold   IS 'Consumo: precio vigente e historial de cambios para la web.';
