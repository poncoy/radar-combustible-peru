"""EXTRACT: descarga las fuentes oficiales de Osinergmin.

- Precios por grifo: Excel SCOP (se actualiza varias veces al día).
- Coordenadas: servicio ArcGIS, capas 35 (grifos) y 36 (GNV).
No transforma nada: devuelve el contenido tal como llega, con su hash.
"""
import hashlib
import json
import time
from dataclasses import dataclass
from datetime import date, datetime
from email.utils import parsedate_to_datetime

import requests

from src import config


@dataclass
class Archivo:
    """Lo descargado + metadatos para el linaje en bronze.archivo."""
    contenido: bytes
    url: str
    hash: str
    modificado_en: datetime | None


def sha256(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


def _get(url: str, intentos: int = config.INTENTOS_DESCARGA, **kwargs) -> requests.Response:
    """GET con reintentos: el servidor de Osinergmin a veces tarda (timeouts medidos)."""
    for intento in range(1, intentos + 1):
        try:
            r = requests.get(url, timeout=config.TIMEOUT_SEGUNDOS, **kwargs)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if intento == intentos:
                raise
            time.sleep(5 * intento)


def urls_precios(hoy: date) -> list[str]:
    """La ruta lleva el año. En enero puede que la carpeta nueva aún no exista,
    así que se prueba el año actual y luego el anterior."""
    return [config.URL_PRECIOS.format(anio=hoy.year), config.URL_PRECIOS.format(anio=hoy.year - 1)]


def descargar_precios(hoy: date | None = None) -> Archivo:
    errores = []
    for url in urls_precios(hoy or date.today()):
        try:
            r = _get(url)
        except requests.HTTPError as e:
            errores.append(f"{url}: {e}")
            continue
        modificado = r.headers.get("Last-Modified")
        return Archivo(r.content, url, sha256(r.content),
                       parsedate_to_datetime(modificado) if modificado else None)
    raise RuntimeError("No se pudo descargar el Excel de precios: " + " | ".join(errores))


def descargar_grifos() -> tuple[Archivo, list[dict]]:
    """Todos los puntos de las capas 35 y 36, paginando de 1000 en 1000."""
    puntos = []
    for capa in config.CAPAS_ARCGIS:
        offset = 0
        while True:
            r = _get(config.URL_ARCGIS.format(capa=capa), params={
                "where": "1=1", "outFields": "*", "outSR": 4326, "f": "json",
                "orderByFields": "OBJECTID",
                "resultOffset": offset, "resultRecordCount": config.TAMANO_PAGINA_ARCGIS})
            features = r.json().get("features", [])
            for f in features:
                # Todos los atributos que mande ArcGIS (si agrega campos, se conservan)
                atributos = {k.lower(): v for k, v in f["attributes"].items()}
                puntos.append({**atributos, "capa": capa,
                               "lon": f["geometry"]["x"], "lat": f["geometry"]["y"]})
            if len(features) < config.TAMANO_PAGINA_ARCGIS:
                break
            offset += config.TAMANO_PAGINA_ARCGIS
    # El hash del conjunto completo permite saber si ArcGIS cambió desde la última carga.
    contenido = json.dumps(sorted(puntos, key=lambda p: (p["capa"], p["objectid"])),
                           sort_keys=True, ensure_ascii=False).encode()
    url = config.URL_ARCGIS.format(capa=",".join(map(str, config.CAPAS_ARCGIS)))
    return Archivo(contenido, url, sha256(contenido), None), puntos
