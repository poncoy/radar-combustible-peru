"""El "precio final" de la web (web/app.js), pasado a Python.

precio final = (surtidor + combustible de ida y vuelta + mantenimiento + tu tiempo) / cantidad
tests/test_precio.py ejecuta el JavaScript real y exige el mismo resultado.
"""
import math

# Valores iniciales del formulario de la web
VALOR_HORA = 11.0            # S/ por hora
DESGASTE_KM = 0.10           # S/ por km
EXTRA_ANTIGUEDAD = 10        # % de consumo extra (auto de 5 a 10 años)
KMH_PROMEDIO = 17.2          # promedio del día en Lima
RADIO_KM = 3.0

# unidad -> (cantidad, rendimiento km/unidad, consumo en ralentí por hora)
UNIDADES = {"Galones": (10, 30, 0.26), "Metros Cúbicos": (12, 10, 1.0), "Kilogramos": (10, 14, 0.8)}
RENDIMIENTO_PROPIO = {"49": 25}   # GLP rinde menos que la gasolina


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def km_por_calles(km_recta: float, tramos: list[dict] | None) -> float:
    if not tramos:
        return km_recta
    tramo = next((t for t in tramos if km_recta < t["hasta_km"]), tramos[-1])
    return km_recta * tramo["factor"]


def costear(precio: float, km: float, cantidad: float, rendimiento: float, ralenti_hora: float,
            kmh: float = KMH_PROMEDIO, valor_hora: float = VALOR_HORA,
            desgaste_km: float = DESGASTE_KM, extra_antiguedad: float = EXTRA_ANTIGUEDAD) -> dict:
    """km = distancia por calles, solo de ida."""
    ida_vuelta = 2 * km
    surtidor = precio * cantidad
    minutos = ida_vuelta / kmh * 60
    atascado = max(0.0, minutos - ida_vuelta / KMH_PROMEDIO * 60)
    galones_viaje = (ida_vuelta / rendimiento + ralenti_hora * atascado / 60) * (1 + extra_antiguedad / 100)
    total = surtidor + galones_viaje * precio + ida_vuelta * desgaste_km + minutos / 60 * valor_hora
    return {"total": total, "precio_final": total / cantidad, "minutos_ida_vuelta": minutos}
