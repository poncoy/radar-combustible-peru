"""Orquestador: ejecuta una fuente registrada dentro de una corrida controlada.

Uso:
    python -m src.pipeline grifos    # coordenadas ArcGIS (semanal o manual)
    python -m src.pipeline precios   # Excel SCOP (cada ~6 h)

Toda la escritura de datos va en UNA transacción: si algo falla, no queda nada a medias
y la corrida se marca como 'fallo' en ops.corrida (con el motivo).
El código de salida distinto de 0 hace que GitHub Actions marque el fallo y avise.
"""
import sys
import time

from src import load
from src.fuentes import FUENTES


def main(fuente: str) -> int:
    if fuente not in FUENTES:
        print(f"Fuente desconocida: '{fuente}'. Disponibles: {', '.join(FUENTES)}")
        return 2
    inicio = time.monotonic()
    with load.conectar() as conn:
        corrida_id = load.iniciar_corrida(conn, fuente)
        try:
            r = FUENTES[fuente](conn, corrida_id)
            conn.commit()                                   # todo o nada
        except Exception as e:
            conn.rollback()
            load.cerrar_corrida(conn, corrida_id, "fallo", error=f"{type(e).__name__}: {e}"[:1000])
            print(f"Corrida {corrida_id} ({fuente}) FALLÓ: {type(e).__name__}: {e}")
            return 1
        load.cerrar_corrida(conn, corrida_id, r["estado"], r.get("archivo_hash"),
                            r.get("leidas"), r.get("cargadas"), r.get("rechazadas"))
    print(f"Corrida {corrida_id} ({fuente}): {r['estado']} en {time.monotonic() - inicio:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
