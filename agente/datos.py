"""Las ÚNICAS consultas que puede hacer el agente. Fijas y con parámetros."""
import os
import sys
import threading
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg

from src import config

LIMA = ZoneInfo(config.ZONA_HORARIA)
PROVINCIAS = sorted({p for r in config.REGIONES.values() for p in r["provincias"]})
TOPE_FILAS = 3000
# Los datos cambian cada hora; abrir conexiones a Neon costaba ~4 s por pregunta.
SEGUNDOS_EN_CACHE = 300
_cache: dict[tuple, tuple[float, list[tuple]]] = {}
_candado = threading.RLock()     # una lectura a la vez: quien espera usa lo que trajo el anterior
_abierta: psycopg.Connection | None = None     # la conexión de la precarga, mientras dura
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


def _conectar() -> psycopg.Connection:
    conn = psycopg.connect(_url(), connect_timeout=15)
    conn.execute("SET statement_timeout = '5s'")
    return conn


def _consultar(sql: str, parametros: tuple = ()) -> list[tuple]:
    clave = (sql, repr(parametros))
    with _candado:
        guardado = _cache.get(clave)
        if guardado and time.monotonic() - guardado[0] < SEGUNDOS_EN_CACHE:
            return guardado[1]
        if _abierta:
            filas = _abierta.execute(sql, parametros).fetchmany(TOPE_FILAS)
        else:
            with _conectar() as conn:
                filas = conn.execute(sql, parametros).fetchmany(TOPE_FILAS)
        _cache[clave] = (time.monotonic(), filas)
        return filas


# «Gasolina» y «gasohol» del mismo tipo se muestran como uno solo (igual que la web):
# código que queda -> (código que se le junta, nombre público)
UNIDOS = {"126": ("124", "Gasolina regular"), "127": ("125", "Gasolina premium")}


def productos() -> list[tuple]:
    filas = _consultar("SELECT cod_producto, nombre_publico, unidad FROM silver.producto ORDER BY orden")
    ocultos = {otro for otro, _nombre in UNIDOS.values()}
    return [(c, UNIDOS[c][1] if c in UNIDOS else n, u) for c, n, u in filas if c not in ocultos]


def distritos() -> list[tuple]:
    """(distrito, lat, lon): promedio de sus grifos, igual que la web."""
    return _consultar("""
        SELECT distrito, round(avg(lat), 5)::float, round(avg(lon), 5)::float
        FROM (SELECT DISTINCT codigo_osinerg, distrito,
                     round(lat::numeric, 5) AS lat, round(lon::numeric, 5) AS lon
              FROM gold.precio_vigente WHERE provincia = ANY(%s)) g
        GROUP BY distrito ORDER BY distrito""", (PROVINCIAS,))


def _filas_de(cod_producto: str) -> list[tuple]:
    return _consultar("""
        SELECT codigo_osinerg, razon_social, distrito, direccion,
               round(lat::numeric, 5)::float, round(lon::numeric, 5)::float, precio::float, fecha_registro
        FROM gold.precio_vigente
        WHERE provincia = ANY(%s) AND cod_producto = %s
        ORDER BY codigo_osinerg""", (PROVINCIAS, cod_producto))


def _por_grifo(cod_producto: str) -> dict[str, tuple[tuple, str]]:
    """grifo -> (fila, código de origen). Con dos códigos manda el de fecha más reciente."""
    codigos = (cod_producto, UNIDOS[cod_producto][0]) if cod_producto in UNIDOS else (cod_producto,)
    elegidos: dict[str, tuple[tuple, str]] = {}
    dia = lambda fila: fila[7].astimezone(LIMA).date()
    for codigo in codigos:
        for fila in _filas_de(codigo):
            actual = elegidos.get(fila[0])
            if actual is None or dia(fila) > dia(actual[0]):
                elegidos[fila[0]] = (fila, codigo)
    return elegidos


def precios_de(cod_producto: str) -> list[tuple]:
    elegidos = _por_grifo(cod_producto)
    return [elegidos[g][0] for g in sorted(elegidos)]


def cambios_de(codigo_grifo: str, cod_producto: str) -> list[tuple]:
    if cod_producto in UNIDOS:      # el historial es el del código cuyo precio se muestra
        cod_producto = _por_grifo(cod_producto).get(codigo_grifo, (None, cod_producto))[1]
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


def _vencida() -> bool:
    return not _cache or time.monotonic() - min(cuando for cuando, _ in list(_cache.values())) >= SEGUNDOS_EN_CACHE


def precargar() -> None:
    """Trae todos los precios con UNA conexión. Si falla, cada consulta se hace sola, como siempre."""
    global _abierta
    with _candado:
        if not _vencida():
            return
        _cache.clear()
        try:
            with _conectar() as _abierta:
                corridas(), distritos()
                for codigo, _nombre, _unidad in productos():
                    _por_grifo(codigo)
        except (psycopg.Error, RuntimeError) as e:
            print(f"no se pudo precargar: {type(e).__name__}", file=sys.stderr, flush=True)
        finally:
            _abierta = None


def precargar_aparte() -> None:
    """Precarga sin hacer esperar a nadie: mientras la IA entiende la pregunta, llegan los precios."""
    if _vencida():
        threading.Thread(target=precargar, daemon=True).start()
