"""Calibración del FACTOR DE RODEO de Lima y Callao con una muestra de rutas reales.

Problema: la web mide distancias en línea recta (haversine), pero en la ciudad se maneja
por calles, con sentidos y desvíos. ¿Cuánto más largo es el camino real?

Método (muestreo estratificado):
1. Orígenes: N puntos al azar cerca de grifos reales (desplazados hasta 1.5 km),
   para representar a una persona en la ciudad.
2. Destinos: para cada origen, grifos en 4 tramos de distancia (0.5–1, 1–3, 3–5, 5–10 km),
   que son las distancias que ofrece la web.
3. Ruta real: OSRM (motor de rutas libre sobre OpenStreetMap), servicio "table":
   una consulta por origen devuelve km y minutos a todos sus destinos.
4. Factor por tramo = mediana(km_por_calles / km_en_línea_recta), con su dispersión (p10–p90).
5. Error: cuánto se equivoca la línea recta vs. la línea recta × factor (MAPE).

Uso:  python -m analisis.factor_rodeo           (≈1 min; respeta 1 consulta por segundo)
Salida: analisis/factor_rodeo.json (lo usa src/publish.py) y analisis/factor_rodeo_muestra.csv
"""
import csv
import json
import math
import random
import statistics
import time
from datetime import date
from pathlib import Path

import requests

OSRM = "https://router.project-osrm.org/table/v1/driving/"   # servidor público de demostración
SEMILLA = 42
N_ORIGENES = 40
POR_TRAMO = 3
TRAMOS = [(0.5, 1), (1, 3), (3, 5), (5, 10)]
DESPLAZAMIENTO_MAX_KM = 1.5
AJUSTE_MAX_M = 300           # si OSRM mueve el punto más de esto para llegar a una calle, se descarta
CARPETA = Path(__file__).resolve().parent


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    rad = math.radians
    a = (math.sin(rad(lat2 - lat1) / 2) ** 2
         + math.cos(rad(lat1)) * math.cos(rad(lat2)) * math.sin(rad(lon2 - lon1) / 2) ** 2)
    return 2 * 6371 * math.asin(math.sqrt(a))


def percentil(valores: list[float], p: float) -> float:
    v = sorted(valores)
    return v[min(len(v) - 1, int(p * len(v)))]


def tramo_de(km: float):
    return next(((a, b) for a, b in TRAMOS if a <= km < b), None)


def muestrear(grifos: list[dict], azar: random.Random) -> list[dict]:
    pares = []
    for i in range(N_ORIGENES):
        base = azar.choice(grifos)
        ang, dist = azar.uniform(0, 2 * math.pi), azar.uniform(0, DESPLAZAMIENTO_MAX_KM)
        origen = (base["lat"] + dist / 111 * math.sin(ang),
                  base["lon"] + dist / (111 * math.cos(math.radians(base["lat"]))) * math.cos(ang))
        destinos = []
        for a, b in TRAMOS:
            candidatos = [g for g in grifos if a <= haversine_km(*origen, g["lat"], g["lon"]) < b]
            destinos += azar.sample(candidatos, min(POR_TRAMO, len(candidatos)))
        if not destinos:
            continue

        coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in [origen] + [(g["lat"], g["lon"]) for g in destinos])
        r = requests.get(OSRM + coords, timeout=30, params={
            "sources": "0", "annotations": "distance,duration"})
        r.raise_for_status()
        datos = r.json()
        ajustes = [w["distance"] for w in datos["destinations"]]
        for j, g in enumerate(destinos, start=1):
            metros, segundos = datos["distances"][0][j], datos["durations"][0][j]
            if metros is None or ajustes[0] > AJUSTE_MAX_M or ajustes[j] > AJUSTE_MAX_M:
                continue
            recta = haversine_km(*origen, g["lat"], g["lon"])
            pares.append({"origen_lat": round(origen[0], 5), "origen_lon": round(origen[1], 5),
                          "grifo": g["id"], "km_recta": round(recta, 3),
                          "km_ruta": round(metros / 1000, 3), "min_ruta_sin_trafico": round(segundos / 60, 1),
                          "factor": round(metros / 1000 / recta, 3)})
        print(f"  origen {i + 1}/{N_ORIGENES}: {len(destinos)} destinos")
        time.sleep(1.1)        # política de uso justo del servidor público
    return pares


def analizar(pares: list[dict]) -> dict:
    por_tramo = []
    for a, b in TRAMOS:
        f = [p["factor"] for p in pares if tramo_de(p["km_recta"]) == (a, b)]
        if f:
            por_tramo.append({"desde_km": a, "hasta_km": b, "n": len(f),
                              "factor": round(statistics.median(f), 2),
                              "p10": round(percentil(f, .10), 2), "p90": round(percentil(f, .90), 2)})
    factor_de = {(t["desde_km"], t["hasta_km"]): t["factor"] for t in por_tramo}

    def mape(estimado):
        return round(100 * statistics.mean(abs(estimado(p) - p["km_ruta"]) / p["km_ruta"] for p in pares), 1)

    todos = [p["factor"] for p in pares]
    return {
        "fecha": date.today().isoformat(),
        "metodo": "Muestreo estratificado por distancia; ruta real con OSRM (OpenStreetMap), sin tráfico",
        "n_pares": len(pares),
        "factor_global": round(statistics.median(todos), 2),
        "por_tramo": por_tramo,
        "error_medio_linea_recta_pct": mape(lambda p: p["km_recta"]),
        "error_medio_con_factor_pct": mape(
            lambda p: p["km_recta"] * factor_de.get(tramo_de(p["km_recta"]), statistics.median(todos))),
        "velocidad_media_sin_trafico_kmh": round(
            sum(p["km_ruta"] for p in pares) / sum(p["min_ruta_sin_trafico"] for p in pares) * 60, 1),
    }


def main() -> None:
    datos = json.loads(Path("web/data/precios.json").read_text())
    grifos = datos["grifos"]
    print(f"Grifos disponibles: {len(grifos)}. Consultando OSRM…")
    pares = muestrear(grifos, random.Random(SEMILLA))

    with (CARPETA / "factor_rodeo_muestra.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(pares[0]))
        w.writeheader()
        w.writerows(pares)
    resultado = analizar(pares)
    (CARPETA / "factor_rodeo.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2))
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
