"""Ubicar un lugar escrito por la persona y medir rutas reales por calles.

Usa dos servicios públicos y gratuitos de OpenStreetMap: Nominatim (buscar el lugar) y OSRM (rutas).
Si cualquiera falla, devuelve None y el agente sigue con el cálculo aproximado.
"""
import json
import os
import urllib.parse
import urllib.request
from functools import lru_cache

from agente import precio

NOMINATIM = "https://nominatim.openstreetmap.org/search"
OSRM = "https://router.project-osrm.org/table/v1/driving/"
SEGUNDOS_DE_ESPERA = 6
MAX_KM_DEL_DISTRITO = 12      # un resultado más lejos es, casi seguro, otro lugar con el mismo nombre
MAX_DESTINOS = 90             # límite de puntos por consulta a OSRM

# minutos con tráfico = base + factor * minutos de OSRM (que es sin tráfico).
# Ajustado con 10 rutas de Lima contra Google Maps: ver agente/evaluacion/calibracion_trafico.json
TRAFICO = {"punta": (8.5, 2.38), "dia": (6.1, 2.05), "noche": (7.6, 1.26)}
RUTA_MAS_CORTA_MEDIDA = 5.6   # por debajo de esto, la base se reduce en proporción


def activas() -> bool:
    return os.environ.get("AGENTE_SIN_RUTAS") != "1"


def franja(hora: int) -> str:
    if 7 <= hora < 10 or 17 <= hora < 21:
        return "punta"
    if hora >= 22 or hora < 6:
        return "noche"
    return "dia"


def minutos_con_trafico(minutos_libre: float, hora: int) -> float:
    base, factor = TRAFICO[franja(hora)]
    return base * min(1.0, minutos_libre / RUTA_MAS_CORTA_MEDIDA) + factor * minutos_libre


def _json(url: str):
    pedido = urllib.request.Request(url, headers={"User-Agent": "agente-precios-combustible/1.0"})
    with urllib.request.urlopen(pedido, timeout=SEGUNDOS_DE_ESPERA) as r:
        return json.load(r)


@lru_cache(maxsize=512)
def ubicar(lugar: str, distrito: str, centro: tuple[float, float]) -> tuple[float, float] | None:
    """(lat, lon) del lugar, o None si no se encuentra cerca de ese distrito."""
    if not activas() or not lugar.strip():
        return None
    for consulta in (f"{lugar}, {distrito}, Lima, Perú", f"{lugar}, Lima, Perú"):
        try:
            hallados = _json(NOMINATIM + "?" + urllib.parse.urlencode(
                {"q": consulta, "format": "json", "limit": 3, "countrycodes": "pe"}))
        except (OSError, ValueError):
            return None
        for h in hallados:
            punto = (float(h["lat"]), float(h["lon"]))
            if precio.haversine_km(centro, punto) <= MAX_KM_DEL_DISTRITO:
                return punto
    return None


def medir(origen: tuple[float, float], destinos: list[tuple[float, float]]) -> list[tuple[float, float]] | None:
    """[(km por calles, minutos sin tráfico)] de ida hasta cada destino, o None si no se pudo."""
    if not activas() or not destinos:
        return None
    medidas: list[tuple[float, float]] = []
    for i in range(0, len(destinos), MAX_DESTINOS):
        lote = destinos[i:i + MAX_DESTINOS]
        puntos = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in [origen, *lote])
        try:
            r = _json(f"{OSRM}{puntos}?sources=0&annotations=distance,duration")
            metros, segundos = r["distances"][0][1:], r["durations"][0][1:]
        except (OSError, ValueError, KeyError, IndexError):
            return None
        if len(metros) != len(lote) or None in metros or None in segundos:
            return None
        medidas += [(m / 1000, s / 60) for m, s in zip(metros, segundos)]
    return medidas
