from datetime import date

import pandas as pd

from src.extract import urls_precios
from src.transform import construir_grifos, normalizar, tipar_precios
from tests.conftest import a_crudo, fila_excel


def test_normalizar_quita_tildes_signos_y_espacios():
    assert normalizar("Av. Perú  N° 1,  Lima") == "AV PERU N 1 LIMA"
    assert normalizar(None) == ""


def test_url_prueba_anio_actual_y_anterior():
    urls = urls_precios(date(2027, 1, 2))
    assert "/2027/" in urls[0] and "/2026/" in urls[1]


def test_tipar_precios_convierte_tipos():
    df = tipar_precios(a_crudo([fila_excel(), fila_excel(PRECIO_VENTA="abc", PRODUCTO_ACTIVO="NO")]))
    assert df.loc[0, "precio"] == 16.5
    assert pd.isna(df.loc[1, "precio"])                      # ilegible -> vacío, no error
    assert str(df.loc[0, "fecha_registro"].tz) == "America/Lima"
    assert df["producto_activo"].tolist() == [True, False]


def _puntos(filas):
    columnas = ["capa", "objectid", "n", "ruc", "distrito", "direccion", "lat", "lon"]
    return pd.DataFrame(filas, columns=columnas)


def test_construir_grifos_usa_los_tres_metodos_y_sin_cruce():
    precios = tipar_precios(a_crudo([
        fila_excel(CODIGO_OSINERG="1", NRO_REGISTRO="1-050-010126"),             # N idéntico
        fila_excel(CODIGO_OSINERG="2", NRO_REGISTRO="2-050-010126"),             # registro renovado
        fila_excel(CODIGO_OSINERG="3", NRO_REGISTRO="3-050-010126", RUC="R3",
                   DIRECCION="Av. Perú 10"),                                     # por RUC+dirección
        fila_excel(CODIGO_OSINERG="4", NRO_REGISTRO="4-050-010126"),             # sin punto
    ]))
    puntos = _puntos([
        (35, 1, "1-050-010126", "R1", "MIRAFLORES", "X", -12.1, -77.0),
        (35, 2, "2-050-150320", "R2", "MIRAFLORES", "Y", -12.2, -77.0),
        (36, 3, "999-071-010101", "R3", "MIRAFLORES", "AV. PERU 10", -12.3, -77.0),
    ])
    g = construir_grifos(precios, puntos).set_index("codigo_osinerg")
    assert g.loc["1", "metodo_cruce"] == "nro_registro"
    assert g.loc["2", "metodo_cruce"] == "codigo_osinerg"
    assert g.loc["3", "metodo_cruce"] == "ruc_dir_normalizada" and g.loc["3", "capa_gis"] == 36
    assert g.loc["4", "metodo_cruce"] == "sin_cruce" and pd.isna(g.loc["4", "lat"])


def test_construir_grifos_un_registro_por_codigo():
    precios = tipar_precios(a_crudo([
        fila_excel(COD_PRODUCTO="126"), fila_excel(COD_PRODUCTO="49", PRECIO_VENTA="8.5")]))
    assert len(construir_grifos(precios, _puntos([]))) == 1
