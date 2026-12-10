"""Fuente 'precios': Excel SCOP de Osinergmin -> bronze -> silver -> gold.
Frecuencia sugerida: cada ~6 h (si el archivo no cambió, termina como 'sin_cambios')."""
import pandas as pd

from src import config, extract, load, quality, respaldo, transform


def correr(conn, corrida_id: int) -> dict:
    archivo = extract.descargar_precios()
    if load.archivo_ya_cargado(conn, archivo.hash):
        return {"estado": "sin_cambios", "archivo_hash": archivo.hash}
    respaldo.guardar(archivo, "precios")      # copia fuera de la base, antes de procesar

    # Reglas bloqueantes antes de escribir nada
    crudo = transform.leer_excel(archivo.contenido)
    resultados = quality.revisar_archivo(crudo, load.filas_ultima_carga(conn, "precios"))

    # Bronze: copia fiel, antes de cualquier limpieza
    load.guardar_archivo(conn, archivo, "precios", len(crudo), corrida_id)
    load.copiar_precios_raw(conn, archivo.hash, crudo)

    # Silver: tipar, validar y cruzar con coordenadas
    precios = transform.tipar_precios(crudo)
    rev_precios = quality.revisar_precios(precios, load.leer_productos(conn),
                                          ahora=pd.Timestamp.now(tz=config.ZONA_HORARIA))
    rev_grifos = quality.revisar_grifos(
        transform.construir_grifos(precios, load.leer_ultimos_puntos(conn)))
    load.guardar_grifos(conn, rev_grifos.validas)
    load.reemplazar_precios(conn, rev_precios.validas, archivo.hash)
    load.guardar_cuarentena(conn, corrida_id, rev_precios.cuarentena + rev_grifos.cuarentena)

    # Gold: historial de cambios
    cambios = load.registrar_historial(conn, corrida_id)
    resultados += rev_precios.resultados + rev_grifos.resultados
    resultados.append(quality.Resultado("cambios_de_precio", "aviso", cambios,
                                        "filas nuevas en gold.precio_historial"))
    load.guardar_resultados(conn, corrida_id, resultados)
    borrados = load.aplicar_retencion(conn)

    apartados = len(rev_precios.cuarentena) + len(rev_grifos.cuarentena)
    print(f"Grifos: {len(rev_grifos.validas)} | precios válidos: {len(rev_precios.validas)} | "
          f"cuarentena: {apartados} | cambios de precio: {cambios} | "
          f"retención bronze: {borrados}")
    return {"estado": "ok", "archivo_hash": archivo.hash, "leidas": len(crudo),
            "cargadas": len(rev_precios.validas), "rechazadas": len(rev_precios.cuarentena)}
