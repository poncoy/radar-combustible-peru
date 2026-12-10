"""TRANSFORM: convierte el dato crudo en tablas limpias y tipadas.

1. leer_excel       -> DataFrame crudo (todo texto), para bronze.
2. tipar_precios    -> tipos correctos (precio numérico, fecha con zona horaria de Lima).
3. construir_grifos -> un grifo por código, con coordenadas cruzadas desde ArcGIS.
Las reglas de calidad (qué se acepta o se aparta) viven en quality.py.
"""
import io
import re
import unicodedata

import pandas as pd

from src import config

COLUMNAS_PUNTO = ["lat", "lon", "capa"]


def leer_excel(contenido: bytes) -> pd.DataFrame:
    """Lee el Excel como texto (no se pierde nada al leer), columnas en minúscula.
    Columnas nuevas que agregue Osinergmin se conservan (van a bronze en JSONB)."""
    df = pd.read_excel(io.BytesIO(contenido), dtype=str)
    df.columns = [str(c).strip().lower() for c in df.columns]
    df.insert(0, "fila", range(2, len(df) + 2))          # fila 1 = encabezado
    return df


def normalizar(texto) -> str:
    """Mayúsculas, sin tildes ni signos, espacios simples: 'Av. Perú  N°1' -> 'AV PERU N 1'."""
    if not isinstance(texto, str):
        return ""
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Z0-9 ]", " ", t.upper())
    return re.sub(r"\s+", " ", t).strip()


def tipar_precios(crudo: pd.DataFrame) -> pd.DataFrame:
    """Columnas con nombres de negocio y tipos correctos. No descarta filas."""
    texto = lambda col: crudo[col].str.strip()
    return pd.DataFrame({
        "fila": crudo["fila"],
        "codigo_osinerg": texto("codigo_osinerg"),
        "nro_registro": texto("nro_registro"),
        "ruc": texto("ruc"),
        "razon_social": texto("razon"),
        "marca": crudo["marca"],
        "actividad": crudo["actividad"],
        "departamento": texto("departamento"),
        "provincia": texto("provincia"),
        "distrito": texto("distrito"),
        "direccion": texto("direccion"),
        "cod_producto": texto("cod_producto"),
        "producto_activo": texto("producto_activo").eq("SI"),
        # errors="coerce": un valor ilegible queda vacío y quality.py lo aparta
        "precio": pd.to_numeric(crudo["precio_venta"], errors="coerce"),
        "fecha_registro": pd.to_datetime(crudo["fcha_registro"], errors="coerce")
                            .dt.tz_localize(config.ZONA_HORARIA),
    })


def _preparar_puntos(puntos: pd.DataFrame) -> pd.DataFrame:
    p = puntos.copy()
    p["codigo"] = p["n"].str.split("-").str[0]
    p["clave"] = (p["ruc"].fillna("") + "|" + p["distrito"].map(normalizar)
                  + "|" + p["direccion"].map(normalizar))
    return p


def construir_grifos(precios: pd.DataFrame, puntos: pd.DataFrame) -> pd.DataFrame:
    """Un grifo por CODIGO_OSINERG, con lat/lon desde ArcGIS (operaciones por conjuntos,
    sin bucles fila a fila: escala igual con 5 mil o 500 mil grifos).

    Prioridad de cruce (medido el 2026-12-10 en Lima y Callao: 99.3 % con coordenadas):
      1. nro_registro: el campo N de ArcGIS es igual a NRO_REGISTRO del Excel.
      2. codigo_osinerg: primera parte de N, si es única en ArcGIS (registro renovado).
      3. ruc_dir_normalizada: RUC + distrito + dirección normalizada, si es única.
      4. sin_cruce: sin coordenadas. No se inventan.
    """
    # Datos del grifo: los del registro más reciente
    grifos = (precios.sort_values("fecha_registro")
              .drop_duplicates("codigo_osinerg", keep="last")
              [["codigo_osinerg", "nro_registro", "ruc", "razon_social", "marca", "actividad",
                "departamento", "provincia", "distrito", "direccion"]]
              .reset_index(drop=True))
    p = _preparar_puntos(puntos)

    # 1. Cualquier NRO_REGISTRO del grifo coincide con N
    pares = precios[["codigo_osinerg", "nro_registro"]].drop_duplicates().sort_values("nro_registro")
    m1 = pares.merge(p.drop_duplicates("n")[["n"] + COLUMNAS_PUNTO],
                     left_on="nro_registro", right_on="n")
    # 2. Código Osinergmin único en ArcGIS
    unicos_codigo = p[~p["codigo"].duplicated(keep=False)]
    m2 = grifos[["codigo_osinerg"]].merge(unicos_codigo[["codigo"] + COLUMNAS_PUNTO],
                                          left_on="codigo_osinerg", right_on="codigo")
    # 3. RUC + distrito + dirección normalizada, única en ArcGIS
    claves = grifos.assign(clave=grifos["ruc"].fillna("") + "|" + grifos["distrito"].map(normalizar)
                           + "|" + grifos["direccion"].map(normalizar))
    unicos_clave = p[~p["clave"].duplicated(keep=False)]
    m3 = claves[["codigo_osinerg", "clave"]].merge(unicos_clave[["clave"] + COLUMNAS_PUNTO], on="clave")

    # Se queda el primer método que funcionó para cada grifo (concat respeta la prioridad)
    cruces = pd.concat([
        m1.assign(metodo_cruce="nro_registro"),
        m2.assign(metodo_cruce="codigo_osinerg"),
        m3.assign(metodo_cruce="ruc_dir_normalizada"),
    ])[["codigo_osinerg", "metodo_cruce"] + COLUMNAS_PUNTO].drop_duplicates("codigo_osinerg")

    resultado = grifos.merge(cruces, on="codigo_osinerg", how="left")
    resultado["metodo_cruce"] = resultado["metodo_cruce"].fillna("sin_cruce")
    return resultado.rename(columns={"capa": "capa_gis"})
