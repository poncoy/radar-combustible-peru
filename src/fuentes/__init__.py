"""Registro de fuentes. Agregar una fuente nueva (ej.: tipo de cambio BCRP):
1. crear src/fuentes/<nombre>.py con una función correr(conn, corrida_id) -> dict
2. registrarla aquí
3. si necesita tablas, crear una migración nueva en sql/migraciones/
"""
from src.fuentes import grifos_arcgis, precios_scop

FUENTES = {
    "grifos": grifos_arcgis.correr,
    "precios": precios_scop.correr,
}
