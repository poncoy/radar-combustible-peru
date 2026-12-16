"""Las ÚNICAS consultas que puede hacer el agente. Fijas y con parámetros."""
import os
import time
from pathlib import Path

import psycopg

from src import config

PROVINCIAS = sorted({p for r in config.REGIONES.values() for p in r["provincias"]})
TOPE_FILAS = 3000
# Los datos cambian cada hora; abrir conexiones a Neon costaba ~4 s por pregunta.
SEGUNDOS_EN_CACHE = 300
_cache: dict[tuple, tuple[float, list[tuple]]] = {}
_ENV = Path(__file__).parent / ".env"


def _url() -> str:
    url = os.environ.get("AGENTE_DATABASE_URL")
    if not url and _ENV.exists():
        for linea in _ENV.read_text().splitlines():
            if linea.startswith("AGENTE_DATABASE_URL="):
                url = linea.split("=", 1)[1].strip().strip("\"'")
    if not url:
        raise RuntimeError("Falta AGENTE_DATABASE_URL (variable de entorno o agente/.env)")
    return url


def _consultar(sql: str, parametros: tuple = ()) -> list[tuple]:
    clave = (sql, repr(parametros))
    guardado = _cache.get(clave)
    if guardado and time.monotonic() - guardado[0] < SEGUNDOS_EN_CACHE:
        return guardado[1]
    with psycopg.connect(_url(), connect_timeout=15) as conn:
        conn.execute("SET statement_timeout = '5s'")
        filas = conn.execute(sql, parametros).fetchmany(TOPE_FILAS)
    _cache[clave] = (time.monotonic(), filas)
    return filas


def productos() -> list[tuple]:
    return _consultar("SELECT cod_producto, nombre_publico, unidad FROM silver.producto ORDER BY orden")


def distritos() -> list[tuple]:
    """(distrito, lat, lon): promedio de sus grifos, igual que la web."""
    return _consultar("""
        SELECT distrito, round(avg(lat), 5)::float, round(avg(lon), 5)::float
        FROM (SELECT DISTINCT codigo_osinerg, distrito,
                     round(lat::numeric, 5) AS lat, round(lon::numeric, 5) AS lon
              FROM gold.precio_vigente WHERE provincia = ANY(%s)) g
        GROUP BY distrito ORDER BY distrito""", (PROVINCIAS,))


def precios_de(cod_producto: str) -> list[tuple]:
    return _consultar("""
        SELECT codigo_osinerg, razon_social, distrito, direccion,
               round(lat::numeric, 5)::float, round(lon::numeric, 5)::float, precio::float, fecha_registro
        FROM gold.precio_vigente
        WHERE provincia = ANY(%s) AND cod_producto = %s
        ORDER BY codigo_osinerg""", (PROVINCIAS, cod_producto))


def cambios_de(codigo_grifo: str, cod_producto: str) -> list[tuple]:
    return _consultar("""
        SELECT vigente_desde, precio::float, precio_anterior::float, variacion::float
        FROM gold.variacion_precio
        WHERE codigo_osinerg = %s AND cod_producto = %s
        ORDER BY vigente_desde DESC LIMIT 10""", (codigo_grifo, cod_producto))


def corridas() -> tuple:
    """(última revisión, última carga con cambios, fecha del último archivo de Osinergmin)."""
    return _consultar("""
        SELECT max(fin) FILTER (WHERE estado IN ('ok', 'sin_cambios')),
               max(fin) FILTER (WHERE estado = 'ok'),
               (SELECT modificado_en FROM bronze.archivo WHERE fuente = 'precios'
                 ORDER BY cargado_en DESC LIMIT 1)
        FROM ops.corrida WHERE fuente = 'precios'""")[0]
