"""LOAD: todo lo que escribe o lee en PostgreSQL (Neon).

La cadena de conexión sale de la variable de entorno DATABASE_URL
(GitHub Secrets en la nube, archivo .env en local). Nunca está en el código.
Cargas masivas con COPY (lo más rápido en PostgreSQL), no fila por fila.
"""
import json
import os
from pathlib import Path

import pandas as pd
import psycopg

from src import config
from src.extract import Archivo
from src.quality import Resultado

COLUMNAS_GRIFO = ["codigo_osinerg", "nro_registro", "ruc", "razon_social", "marca", "actividad",
                  "departamento", "provincia", "distrito", "direccion", "lat", "lon",
                  "capa_gis", "metodo_cruce"]


def _url_desde_env() -> str:
    """Lee DATABASE_URL del entorno; en local, del archivo .env si no está definida."""
    url = os.environ.get("DATABASE_URL")
    if not url and Path(".env").exists():
        for linea in Path(".env").read_text().splitlines():
            if linea.startswith("DATABASE_URL="):
                url = linea.split("=", 1)[1].strip()
    if not url:
        raise RuntimeError("Falta DATABASE_URL (variable de entorno o archivo .env)")
    return url


def conectar() -> psycopg.Connection:
    return psycopg.connect(_url_desde_env(), connect_timeout=30)


def _python(valor):
    """NaN/NaT -> None y tipos de numpy -> tipos de Python (lo que entiende psycopg)."""
    if valor is None or (not isinstance(valor, (list, dict, str)) and pd.isna(valor)):
        return None
    return valor.item() if hasattr(valor, "item") else valor


def _filas(df: pd.DataFrame) -> list[tuple]:
    return [tuple(_python(v) for v in fila) for fila in df.itertuples(index=False)]


def _copiar(conn, tabla: str, columnas: list[str], filas) -> None:
    with conn.cursor() as cur, cur.copy(f"COPY {tabla} ({', '.join(columnas)}) FROM STDIN") as copia:
        for fila in filas:
            copia.write_row(fila)


# ---------- ops ----------

def iniciar_corrida(conn, fuente: str) -> int:
    """Se confirma enseguida (commit) para que quede registro aunque la corrida falle."""
    corrida_id = conn.execute(
        "INSERT INTO ops.corrida (fuente, github_run_id) VALUES (%s, %s) RETURNING corrida_id",
        (fuente, os.environ.get("GITHUB_RUN_ID"))).fetchone()[0]
    conn.commit()
    return corrida_id


def cerrar_corrida(conn, corrida_id: int, estado: str, archivo_hash: str | None = None,
                   leidas: int | None = None, cargadas: int | None = None,
                   rechazadas: int | None = None, error: str | None = None) -> None:
    conn.execute("""
        UPDATE ops.corrida SET fin = now(), estado = %s, archivo_hash = %s, filas_leidas = %s,
               filas_cargadas = %s, filas_rechazadas = %s, mensaje_error = %s
        WHERE corrida_id = %s""",
        (estado, archivo_hash, leidas, cargadas, rechazadas, error, corrida_id))
    conn.commit()


def guardar_resultados(conn, corrida_id: int, resultados: list[Resultado]) -> None:
    with conn.cursor() as cur:
        cur.executemany("""
            INSERT INTO ops.resultado_calidad
                (corrida_id, regla, severidad, filas_afectadas, aprobada, detalle)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (corrida_id, regla) DO NOTHING""",
            [(corrida_id, r.regla, r.severidad, r.filas_afectadas, r.aprobada, r.detalle)
             for r in resultados])


def filas_ultima_carga(conn, fuente: str) -> int | None:
    """Filas del último archivo cargado de esa fuente (para la regla 7)."""
    fila = conn.execute("""
        SELECT filas FROM bronze.archivo WHERE fuente = %s
        ORDER BY cargado_en DESC LIMIT 1""", (fuente,)).fetchone()
    return fila[0] if fila else None


# ---------- bronze ----------

def archivo_ya_cargado(conn, archivo_hash: str) -> bool:
    return conn.execute("SELECT 1 FROM bronze.archivo WHERE archivo_hash = %s",
                        (archivo_hash,)).fetchone() is not None


def guardar_archivo(conn, archivo: Archivo, fuente: str, filas: int, corrida_id: int) -> None:
    conn.execute("""
        INSERT INTO bronze.archivo
            (archivo_hash, fuente, url, tamano_bytes, filas, modificado_en, corrida_id, contenido)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (archivo.hash, fuente, archivo.url, len(archivo.contenido), filas,
         archivo.modificado_en, corrida_id, archivo.contenido))


def copiar_precios_raw(conn, archivo_hash: str, crudo: pd.DataFrame) -> None:
    """Cada fila del Excel completa en JSONB: columnas nuevas incluidas."""
    datos = crudo.drop(columns="fila")
    _copiar(conn, "bronze.precios_raw", ["archivo_hash", "fila", "datos"],
            ((archivo_hash, int(fila), json.dumps({k: _python(v) for k, v in registro.items()},
                                                   ensure_ascii=False))
             for fila, registro in zip(crudo["fila"], datos.to_dict("records"))))


def copiar_grifos_raw(conn, archivo_hash: str, puntos: list[dict]) -> None:
    _copiar(conn, "bronze.grifos_raw", ["archivo_hash", "capa", "objectid", "datos"],
            ((archivo_hash, p["capa"], p["objectid"], json.dumps(p, ensure_ascii=False))
             for p in puntos))


def leer_ultimos_puntos(conn) -> pd.DataFrame:
    """Puntos ArcGIS de la carga de grifos más reciente."""
    filas = conn.execute("""
        SELECT datos FROM bronze.grifos_raw
        WHERE archivo_hash = (SELECT archivo_hash FROM bronze.archivo
                              WHERE fuente = 'grifos' ORDER BY cargado_en DESC LIMIT 1)""").fetchall()
    if not filas:
        raise RuntimeError("No hay coordenadas en bronze: ejecuta primero la fuente 'grifos'")
    return pd.DataFrame([f[0] for f in filas])


def aplicar_retencion(conn) -> dict:
    """Dos políticas (ver migración V007):
    1. Filas JSONB: solo las del último archivo de cada fuente.
    2. Archivos originales de precios: los de los últimos N días.
    El último archivo de cada fuente nunca se borra, aunque sea antiguo."""
    ultimos = """SELECT DISTINCT ON (fuente) archivo_hash FROM bronze.archivo
                 ORDER BY fuente, cargado_en DESC"""
    filas = conn.execute(f"""
        DELETE FROM bronze.precios_raw WHERE archivo_hash NOT IN ({ultimos})""").rowcount
    filas += conn.execute(f"""
        DELETE FROM bronze.grifos_raw WHERE archivo_hash NOT IN ({ultimos})""").rowcount
    archivos = conn.execute(f"""
        DELETE FROM bronze.archivo
        WHERE fuente = 'precios' AND cargado_en < now() - make_interval(days => %s)
          AND archivo_hash NOT IN ({ultimos})""", (config.RETENCION_ARCHIVOS_DIAS,)).rowcount
    return {"filas_borradas": filas, "archivos_borrados": archivos}


# ---------- silver ----------

def leer_productos(conn) -> pd.DataFrame:
    filas = conn.execute(
        "SELECT cod_producto, precio_min::float, precio_max::float FROM silver.producto").fetchall()
    return pd.DataFrame(filas, columns=["cod_producto", "precio_min", "precio_max"])


def guardar_grifos(conn, grifos: pd.DataFrame) -> None:
    """Upsert masivo: COPY a una tabla temporal y un solo INSERT ... ON CONFLICT."""
    conn.execute("""CREATE TEMP TABLE tmp_grifo (LIKE silver.grifo INCLUDING DEFAULTS)
                    ON COMMIT DROP""")
    # capa_gis llega como decimal (35.0) porque pandas usa NaN para los vacíos; la tabla pide entero
    datos = grifos[COLUMNAS_GRIFO].astype({"capa_gis": "Int64"})
    _copiar(conn, "tmp_grifo", COLUMNAS_GRIFO, _filas(datos))
    columnas = ", ".join(COLUMNAS_GRIFO)
    actualizar = ", ".join(f"{c} = EXCLUDED.{c}" for c in COLUMNAS_GRIFO[1:])
    conn.execute(f"""
        INSERT INTO silver.grifo ({columnas}) SELECT {columnas} FROM tmp_grifo
        ON CONFLICT (codigo_osinerg) DO UPDATE SET {actualizar}, actualizado_en = now()""")


def reemplazar_precios(conn, precios: pd.DataFrame, archivo_hash: str) -> None:
    """silver.precio es la foto del último archivo: se vacía y se vuelve a llenar
    dentro de la misma transacción (nadie ve la tabla a medio cargar)."""
    conn.execute("DELETE FROM silver.precio")
    datos = precios[["codigo_osinerg", "cod_producto", "precio", "fecha_registro"]].assign(
        archivo_hash=archivo_hash)
    _copiar(conn, "silver.precio", list(datos.columns), _filas(datos))


def guardar_cuarentena(conn, corrida_id: int, apartados: list[dict]) -> None:
    _copiar(conn, "silver.cuarentena", ["corrida_id", "origen", "regla", "detalle", "registro"],
            ((corrida_id, a["origen"], a["regla"], a["detalle"],
              json.dumps({k: _python(v) for k, v in a["registro"].items()},
                         default=str, ensure_ascii=False)) for a in apartados))


# ---------- gold ----------

def registrar_historial(conn, corrida_id: int) -> int:
    """Agrega una fila solo si el precio es distinto del último guardado para ese
    grifo y producto. Repetir la corrida no duplica nada (regla 8)."""
    return conn.execute("""
        INSERT INTO gold.precio_historial
            (codigo_osinerg, cod_producto, precio, vigente_desde, corrida_id)
        SELECT p.codigo_osinerg, p.cod_producto, p.precio, p.fecha_registro, %s
        FROM silver.precio p
        LEFT JOIN LATERAL (
            SELECT h.precio FROM gold.precio_historial h
            WHERE h.codigo_osinerg = p.codigo_osinerg AND h.cod_producto = p.cod_producto
            ORDER BY h.vigente_desde DESC LIMIT 1
        ) ultimo ON true
        WHERE ultimo.precio IS DISTINCT FROM p.precio
        ON CONFLICT DO NOTHING""", (corrida_id,)).rowcount
