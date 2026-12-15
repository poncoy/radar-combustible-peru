"""Comprueba que el usuario del agente puede leer y NO puede escribir.

Uso: python -m agente.probar_permisos
Cada intento pide una transacción de escritura, para probar que protegen los PERMISOS
(no solo el modo de solo lectura), y se revierte por si algo llegara a pasar.
"""
import sys

import psycopg

from agente import datos

ESCRITURAS = {
    "INSERT": "INSERT INTO ops.corrida (fuente) VALUES ('prueba_permisos')",
    "UPDATE": "UPDATE silver.producto SET orden = orden",
    "DELETE": "DELETE FROM ops.corrida WHERE false",
    "DROP": "DROP VIEW gold.precio_vigente",
    "LEER OTRA TABLA": "SELECT 1 FROM silver.grifo LIMIT 1",
}


def main() -> int:
    fallas = 0
    with psycopg.connect(datos._url(), autocommit=True, connect_timeout=15) as conn:
        usuario = conn.execute("SELECT current_user").fetchone()[0]
        print("Usuario:", usuario)
        if usuario != "agente_lectura":
            print("ALTO: la conexión no usa agente_lectura; no se prueba nada.")
            return 1
        conn.execute("SELECT 1 FROM gold.precio_vigente LIMIT 1")
        print("OK     SELECT permitido")
        for nombre, sql in ESCRITURAS.items():
            try:
                with conn.transaction(force_rollback=True):
                    conn.execute("SET TRANSACTION READ WRITE")
                    conn.execute(sql)
                print(f"FALLA  {nombre}: se permitió")
                fallas += 1
            except psycopg.errors.InsufficientPrivilege:
                print(f"OK     {nombre} rechazado")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
