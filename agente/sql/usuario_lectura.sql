-- Usuario del agente: SOLO lectura y SOLO sobre lo que usan sus herramientas.
-- Se ejecuta A MANO en el editor SQL de Neon (no va en sql/migraciones).
-- Antes de ejecutar, reemplaza PON_AQUI_LA_CLAVE. No guardes la clave en este archivo.

CREATE ROLE agente_lectura WITH LOGIN PASSWORD 'PON_AQUI_LA_CLAVE' CONNECTION LIMIT 5;

ALTER ROLE agente_lectura SET statement_timeout = '5s';
ALTER ROLE agente_lectura SET default_transaction_read_only = on;

GRANT USAGE ON SCHEMA gold, silver, ops, bronze TO agente_lectura;
GRANT SELECT ON gold.precio_vigente, gold.variacion_precio TO agente_lectura;
GRANT SELECT ON silver.producto TO agente_lectura;
GRANT SELECT ON ops.corrida TO agente_lectura;
GRANT SELECT (fuente, modificado_en, cargado_en) ON bronze.archivo TO agente_lectura;
