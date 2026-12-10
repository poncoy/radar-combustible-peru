"""Fuente 'grifos': coordenadas de Osinergmin (ArcGIS). Solo llega hasta bronze;
la fuente 'precios' las cruza en silver. Frecuencia sugerida: semanal."""
from src import extract, load, respaldo


def correr(conn, corrida_id: int) -> dict:
    archivo, puntos = extract.descargar_grifos()
    if load.archivo_ya_cargado(conn, archivo.hash):
        return {"estado": "sin_cambios", "archivo_hash": archivo.hash, "leidas": len(puntos)}
    respaldo.guardar(archivo, "grifos")       # copia fuera de la base
    load.guardar_archivo(conn, archivo, "grifos", len(puntos), corrida_id)
    load.copiar_grifos_raw(conn, archivo.hash, puntos)
    load.aplicar_retencion(conn)
    return {"estado": "ok", "archivo_hash": archivo.hash, "leidas": len(puntos),
            "cargadas": len(puntos), "rechazadas": 0}
