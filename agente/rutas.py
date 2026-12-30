"""Ubicar un lugar escrito por la persona y medir rutas reales por calles.

Usa dos servicios públicos y gratuitos de OpenStreetMap: Nominatim (buscar el lugar) y OSRM (rutas).
Si cualquiera falla, devuelve None y el agente sigue con el cálculo aproximado.
"""
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime
from functools import lru_cache

from agente import precio

NOMINATIM = "https://nominatim.openstreetmap.org/search"
OSRM = "https://router.project-osrm.org/table/v1/driving/"
SEGUNDOS_DE_ESPERA = 6
MAX_KM_DEL_DISTRITO = 12      # un resultado más lejos es, casi seguro, otro lugar con el mismo nombre
MAX_DESTINOS = 90             # límite de puntos por consulta a OSRM

TOMTOM = "https://api.tomtom.com/routing/1/calculateRoute/"   # tráfico en vivo, igual que la web
VIGENCIA_TRAFICO = 5 * 60     # segundos que vale una medida, igual que la web
_vivos: dict[tuple, tuple[float, float]] = {}     # (origen, destino, salida) -> (cuándo se midió, minutos)


def activas() -> bool:
    return os.environ.get("AGENTE_SIN_RUTAS") != "1"


def minutos_en_vivo(origen: tuple[float, float], destino: tuple[float, float],
                    salida: datetime | None = None) -> float | None:
    """Minutos de ida (TomTom) con el tráfico de ahora o, si hay salida, el previsto para esa hora.
    None si no hay clave o no respondió.

    La clave va en la variable de entorno TOMTOM_KEY (Render), nunca en el código.
    """
    clave = os.environ.get("TOMTOM_KEY", "")
    if not activas() or not clave:
        return None
    ahora = time.monotonic()
    for vieja in [k for k, (cuando, _) in list(_vivos.items()) if ahora - cuando >= VIGENCIA_TRAFICO]:
        _vivos.pop(vieja, None)
    guardado = _vivos.get((origen, destino, salida))
    if guardado:
        return guardado[1]
    trazo = f"{origen[0]:.5f},{origen[1]:.5f}:{destino[0]:.5f},{destino[1]:.5f}"
    url = f"{TOMTOM}{trazo}/json?traffic=true&travelMode=car&key={urllib.parse.quote(clave)}"
    if salida:
        url += "&departAt=" + urllib.parse.quote(salida.isoformat(timespec="seconds"))
    try:
        minutos = _json(url)["routes"][0]["summary"]["travelTimeInSeconds"] / 60
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None               # una falla no se guarda: la próxima pregunta vuelve a intentar
    _vivos[origen, destino, salida] = (ahora, minutos)
    return minutos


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
