import pandas as pd
import pytest

from src.quality import ErrorBloqueante, revisar_archivo, revisar_grifos, revisar_precios
from src.transform import tipar_precios
from tests.conftest import a_crudo, fila_excel


def reglas(rev):
    return {r.regla: r.filas_afectadas for r in rev.resultados}


# ---------- bloqueantes ----------

def test_falta_columna_bloquea():
    crudo = a_crudo([fila_excel()]).drop(columns=["precio_venta"])
    with pytest.raises(ErrorBloqueante, match="columnas_esperadas"):
        revisar_archivo(crudo, None)


def test_caida_brusca_de_filas_bloquea():
    with pytest.raises(ErrorBloqueante, match="caida_de_filas"):
        revisar_archivo(a_crudo([fila_excel()] * 5), filas_ultima_carga=100)


def test_archivo_normal_pasa():
    resultados = revisar_archivo(a_crudo([fila_excel()] * 90), filas_ultima_carga=100)
    assert all(r.aprobada for r in resultados)


# ---------- precios ----------

def test_cada_regla_aparta_su_fila(productos, ahora):
    precios = tipar_precios(a_crudo([
        fila_excel(CODIGO_OSINERG="1"),                                   # válida
        fila_excel(CODIGO_OSINERG="2", COD_PRODUCTO="52"),                # fuera del catálogo
        fila_excel(CODIGO_OSINERG="3", PRODUCTO_ACTIVO="NO"),             # inactivo
        fila_excel(CODIGO_OSINERG="4", PRECIO_VENTA="2.00"),              # fuera de rango
        fila_excel(CODIGO_OSINERG="5", FCHA_REGISTRO="2027-01-01 00:00:00"),   # futura
        fila_excel(CODIGO_OSINERG="6", FCHA_REGISTRO="2026-12-01 00:00:00"),   # duplicado viejo
        fila_excel(CODIGO_OSINERG="6", FCHA_REGISTRO="2026-12-08 00:00:00"),   # se queda
    ]))
    rev = revisar_precios(precios, productos, ahora)
    assert sorted(rev.validas["codigo_osinerg"]) == ["1", "6"]
    assert rev.validas.loc[rev.validas.codigo_osinerg == "6", "fecha_registro"].iloc[0].day == 8
    r = reglas(rev)
    assert r["producto_reconocido"] == 1 and r["producto_activo"] == 1
    assert r["precio_en_rango"] == 1 and r["fecha_no_futura"] == 1 and r["sin_duplicados"] == 1
    assert len(rev.cuarentena) == 5
    assert {a["regla"] for a in rev.cuarentena} >= {"precio_en_rango", "sin_duplicados"}


def test_precio_antiguo_solo_avisa(productos, ahora):
    precios = tipar_precios(a_crudo([fila_excel(FCHA_REGISTRO="2026-10-01 00:00:00")]))
    rev = revisar_precios(precios, productos, ahora)
    assert len(rev.validas) == 1 and reglas(rev)["precio_antiguo"] == 1


# ---------- grifos ----------

def test_coordenadas_fuera_de_lima_se_anulan_pero_el_grifo_queda():
    grifos = pd.DataFrame({
        "codigo_osinerg": ["1", "2", "3"],
        "provincia": ["LIMA", "LIMA", "PIURA"],
        "lat": [-12.1, -5.14, -5.19], "lon": [-77.0, -79.0, -80.6],
        "capa_gis": [35, 35, 35],
        "metodo_cruce": ["nro_registro"] * 3,
    })
    rev = revisar_grifos(grifos)
    assert len(rev.validas) == 3                                  # nadie se descarta
    assert rev.validas.set_index("codigo_osinerg").loc["2", "metodo_cruce"] == "sin_cruce"
    assert pd.isna(rev.validas.set_index("codigo_osinerg").loc["2", "lat"])
    assert rev.validas.set_index("codigo_osinerg").loc["3", "lat"] == -5.19   # Piura es válido
    assert reglas(rev)["coordenadas_validas"] == 1


def test_columna_nueva_no_bloquea_y_se_avisa():
    crudo = a_crudo([fila_excel()]).assign(columna_futura="x")
    r = {x.regla: x.filas_afectadas for x in revisar_archivo(crudo, None)}
    assert r["columnas_nuevas"] == 1
