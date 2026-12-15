"""Herramientas sobre una muestra fija y FICTICIA (sin base de datos)."""
from datetime import datetime, timedelta, timezone

import pytest

from agente import datos, herramientas

HOY = datetime.now(timezone.utc)
VIEJA = HOY - timedelta(days=40)


def grifo(codigo, lat, valor, fecha=HOY, distrito="LINCE"):
    return (codigo, f"GRIFO {codigo}", distrito, "Av. Prueba 1", lat, -77.035, valor, fecha)


@pytest.fixture(autouse=True)
def muestra(monkeypatch):
    monkeypatch.setattr(datos, "productos", lambda: [
        ("126", "Gasohol regular", "Galones"), ("127", "Gasohol premium", "Galones"),
        ("49", "GLP vehicular", "Galones")])
    monkeypatch.setattr(datos, "distritos", lambda: [("LINCE", -12.085, -77.035),
                                                     ("SANTIAGO DE SURCO", -12.14, -76.99)])
    monkeypatch.setattr(datos, "precios_de", lambda cod: [
        grifo("A", -12.086, 10.00), grifo("B", -12.095, 8.00),
        grifo("C", -12.087, 5.00, VIEJA), grifo("D", -12.30, 1.00)])
    monkeypatch.setattr(datos, "cambios_de", lambda g, p: [(HOY, 8.0, 8.5, -0.5)])
    monkeypatch.setattr(datos, "corridas", lambda: (HOY - timedelta(hours=2), HOY, HOY))


def test_ordena_por_precio_final_y_deja_antiguos_al_final():
    r = herramientas.buscar_grifos("glp", "lince", limite=10)
    assert [g["grifo"] for g in r["mejor_precio_final"]] == ["GRIFO B", "GRIFO A", "GRIFO C"]
    assert r["mejor_precio_final"][-1]["precio_antiguo"] is True
    assert r["supuestos"] == {"cantidad": 10, "rendimiento_km": 25, "radio_km": 3.0,
                              "origen": "centro del distrito"}
    assert r["grifos_en_radio"] == 3          # D está a más de 3 km
    assert [g["grifo"] for g in r["mas_baratos_en_el_distrito"]][0] == "GRIFO D"


@pytest.mark.parametrize("argumentos", [("gasohol", "lince"), ("kerosene", "lince"), ("glp", "cusco")])
def test_sin_datos_o_ambiguo_devuelve_error(argumentos):
    assert "error" in herramientas.buscar_grifos(*argumentos)


def test_alias_de_distrito():
    assert herramientas.buscar_grifos("GLP", "Surco")["distrito"] == "SANTIAGO DE SURCO"


def test_historial_y_estado():
    r = herramientas.historial_precio("B", "glp")
    assert r["cambios"][0]["cambio"] == -0.5 and r["grifo"] == "GRIFO B"
    assert "error" in herramientas.historial_precio("ZZZ", "glp")
    assert herramientas.estado_datos()["horas_desde_ultima_revision"] == pytest.approx(2, abs=0.1)


def test_la_fecha_del_precio_es_la_de_lima():
    noche = datetime(2026, 12, 15, 2, 56, tzinfo=timezone.utc)      # 14/12 a las 21:56 en Lima
    ficha = herramientas._ficha(grifo("A", -12.086, 10.0, noche), noche)
    assert ficha["fecha_precio"] == "2026-12-14"
