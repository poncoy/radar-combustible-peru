"""Prueba de cruce: precios SCOP (Excel) vs. coordenadas ArcGIS (capas 35 y 36).

Uso:  python exploracion/prueba_cruce.py data/raw/Ultimos-Precios-Registrados-EVPC.xlsx
Mide cuántos grifos de Lima Metropolitana y Callao obtienen coordenadas, por método.
"""
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

import pandas as pd
import requests

BASE = ("https://gisem.osinergmin.gob.pe/serverosih/rest/services/"
        "Hidrocarburos_Liquidos/HIDROCARBUROS_LIQUIDOS/MapServer")
CACHE = Path("data/raw")


def pedir_pagina(capa: int, offset: int, intentos: int = 3) -> list:
    """Una página de la capa; reintenta si el servidor tarda (timeouts intermitentes)."""
    for intento in range(1, intentos + 1):
        try:
            r = requests.get(f"{BASE}/{capa}/query", timeout=30, params={
                "where": "1=1", "outFields": "*", "outSR": 4326, "f": "json",
                "orderByFields": "OBJECTID",
                "resultOffset": offset, "resultRecordCount": 1000})
            r.raise_for_status()
            return r.json()["features"]
        except requests.RequestException as e:
            print(f"  intento {intento} falló ({type(e).__name__})")
            if intento == intentos:
                raise
            time.sleep(5 * intento)


def descargar_capa(capa: int) -> pd.DataFrame:
    """Descarga todos los puntos de una capa paginando de 1000 en 1000."""
    destino = CACHE / f"arcgis_capa_{capa}.json"
    if destino.exists():
        filas = json.loads(destino.read_text())
    else:
        filas, offset = [], 0
        while True:
            feats = pedir_pagina(capa, offset)
            print(f"  capa {capa}: offset {offset} -> {len(feats)} puntos")
            filas += [{**f["attributes"], "lon": f["geometry"]["x"],
                       "lat": f["geometry"]["y"]} for f in feats]
            if len(feats) < 1000:
                break
            offset += 1000
        destino.write_text(json.dumps(filas))
    df = pd.DataFrame(filas)
    df["capa"] = capa
    return df


def normalizar(texto) -> str:
    """Mayúsculas, sin tildes ni signos, espacios simples."""
    if not isinstance(texto, str):
        return ""
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Z0-9 ]", " ", t.upper())
    return re.sub(r"\s+", " ", t).strip()


def es_lima_callao(df: pd.DataFrame) -> pd.Series:
    return (df.PROVINCIA.eq("LIMA") & df.DEPARTAMENTO.eq("LIMA")) | \
        df.PROVINCIA.str.contains("CALLAO", na=False)


def main(ruta_excel: str) -> None:
    precios = pd.read_excel(ruta_excel, dtype=str)
    precios = precios[es_lima_callao(precios)]
    # Un registro por grifo: la fila con el NRO_REGISTRO más reciente
    precios["fecha"] = pd.to_datetime(precios.FCHA_REGISTRO)
    grifos = (precios.sort_values("fecha")
              .groupby("CODIGO_OSINERG").tail(1)
              [["CODIGO_OSINERG", "NRO_REGISTRO", "RUC", "DISTRITO", "DIRECCION"]])
    registros = precios.groupby("CODIGO_OSINERG").NRO_REGISTRO.agg(set)

    gis = pd.concat([descargar_capa(35), descargar_capa(36)], ignore_index=True)
    print(f"ArcGIS: capa 35 = {(gis.capa == 35).sum()}, capa 36 = {(gis.capa == 36).sum()}")
    gis["codigo"] = gis.N.str.split("-").str[0]
    gis_lc = gis[es_lima_callao(gis)]

    # Método 1: NRO_REGISTRO idéntico a N (cualquiera de los registros del grifo)
    por_n = gis.drop_duplicates("N").set_index("N")
    # Método 2: código Osinergmin (primera parte de N), si es único en ArcGIS
    cod_unico = gis.groupby("codigo").filter(lambda g: len(g) == 1).set_index("codigo")
    # Método 3: RUC + distrito + dirección normalizada
    gis["clave"] = gis.RUC.fillna("") + "|" + gis.DISTRITO.map(normalizar) + "|" + \
        gis.DIRECCION.map(normalizar)
    por_clave = gis.groupby("clave").filter(lambda g: len(g) == 1).set_index("clave")

    resultados = []
    for g in grifos.itertuples():
        metodo, punto = "sin_cruce", None
        for n in registros[g.CODIGO_OSINERG]:
            if n in por_n.index:
                metodo, punto = "nro_registro", por_n.loc[n]
                break
        if punto is None and g.CODIGO_OSINERG in cod_unico.index:
            metodo, punto = "codigo_osinerg", cod_unico.loc[g.CODIGO_OSINERG]
        if punto is None:
            clave = f"{g.RUC}|{normalizar(g.DISTRITO)}|{normalizar(g.DIRECCION)}"
            if clave in por_clave.index:
                metodo, punto = "ruc_dir_normalizada", por_clave.loc[clave]
        resultados.append({
            "codigo_osinerg": g.CODIGO_OSINERG, "metodo": metodo,
            "capa": None if punto is None else punto.capa,
            "lat": None if punto is None else punto.lat,
            "lon": None if punto is None else punto.lon,
            "distrito_coincide": None if punto is None else
            normalizar(punto.DISTRITO) == normalizar(g.DISTRITO)})
    res = pd.DataFrame(resultados)

    total = len(res)
    print(f"\nGrifos con precio en Lima Metropolitana y Callao: {total}")
    resumen = res.metodo.value_counts()
    for metodo in ["nro_registro", "codigo_osinerg", "ruc_dir_normalizada", "sin_cruce"]:
        n = resumen.get(metodo, 0)
        print(f"  {metodo:22s} {n:5d}  ({n / total:6.1%})")
    con = res[res.metodo != "sin_cruce"]
    print(f"\nCapa de origen: {con.capa.value_counts().to_dict()}")
    print(f"Distrito ArcGIS distinto al del Excel: {(~con.distrito_coincide.astype(bool)).sum()}")
    fuera = con[~con.lat.between(-18.4, -0.0) | ~con.lon.between(-81.4, -68.6)]
    print(f"Coordenadas fuera del Perú: {len(fuera)}")
    fuera_lima = con[~con.lat.between(-12.6, -11.5) | ~con.lon.between(-77.3, -76.6)]
    print(f"Coordenadas fuera del recuadro de Lima/Callao: {len(fuera_lima)}")
    dup = con.groupby(["lat", "lon"]).size()
    print(f"Puntos compartidos por >1 grifo: {(dup > 1).sum()}")
    print(f"\nPuntos ArcGIS en Lima/Callao sin precio en el Excel: "
          f"{(~gis_lc.codigo.isin(grifos.CODIGO_OSINERG)).sum()} de {len(gis_lc)}")
    res.to_csv(CACHE / "resultado_cruce.csv", index=False)


if __name__ == "__main__":
    main(sys.argv[1])
