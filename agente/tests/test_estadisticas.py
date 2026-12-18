from datetime import datetime

import pytest

from agente import datos, guardas, herramientas, tarjetas

AHORA = datetime(2026, 12, 17, 9, tzinfo=herramientas.LIMA)
PRODUCTOS = [("49", "GLP vehicular", "Galones"), ("124", "Gasolina regular", "Galones")]
GLP = [("1", "REPSOL COMERCIAL S.A.C.", "SURCO", "AV. A", -12.1, -77.0, 8.0, AHORA),
       ("2", "PRIMAX S.A.", "MIRAFLORES", "AV. B", -12.1, -77.0, 9.0, AHORA),
       ("3", "REPSOL COMERCIAL S.A.C.", "SURCO", "AV. C", -12.1, -77.0, 10.0, AHORA),
       ("4", "VIEJO", "SURCO", "AV. D", -12.1, -77.0, 1.0, datetime(2026, 1, 1, tzinfo=herramientas.LIMA))]
GASOLINA = [("1", "REPSOL COMERCIAL S.A.C.", "SURCO", "AV. A", -12.1, -77.0, 20.0, AHORA),
            ("2", "PRIMAX S.A.", "MIRAFLORES", "AV. B", -12.1, -77.0, 22.0, AHORA)]


@pytest.fixture(autouse=True)
def base(monkeypatch):
    monkeypatch.setattr(herramientas, "_ahora", lambda: AHORA)
    monkeypatch.setattr(datos, "productos", lambda: PRODUCTOS)
    monkeypatch.setattr(datos, "distritos", lambda: [("SANTIAGO DE SURCO", -12.1, -77.0), ("MIRAFLORES", -12.1, -77.0)])
    monkeypatch.setattr(datos, "precios_de", lambda c: {"49": GLP, "124": GASOLINA}[c])
    monkeypatch.setattr(datos, "corridas", lambda: (AHORA, AHORA, AHORA))
    for lista in (GLP, GASOLINA):       # el distrito debe ser el del catálogo
        lista[:] = [(f[0], f[1], "SANTIAGO DE SURCO" if f[2] == "SURCO" else f[2], *f[3:]) for f in lista]


def test_promedio_ignora_precios_antiguos():
    r = herramientas.estadisticas("GLP")
    assert r["combustibles"][0]["promedio"] == 9.0 and r["combustibles"][0]["grifos"] == 3
    assert r["combustibles"][0]["minimo"] == 8.0 and r["combustibles"][0]["maximo"] == 10.0


def test_dos_combustibles_y_el_grifo_mas_parecido():
    r = herramientas.estadisticas("GLP, gasolina regular")
    assert [c["promedio"] for c in r["combustibles"]] == [9.0, 21.0]
    assert r["grifo_mas_parecido_al_promedio"]["codigo_grifo"] in {"1", "2"}
    assert r["grifos_que_venden_todos"] == 2


def test_filtra_por_marca_y_distrito():
    assert herramientas.estadisticas("GLP", marca="repsol")["combustibles"][0]["grifos"] == 2
    assert herramientas.estadisticas("GLP", distrito="Surco")["combustibles"][0]["promedio"] == 9.0
    assert "error" in herramientas.estadisticas("GLP", marca="zzz")
    assert "error" in herramientas.estadisticas("cerveza")


def test_comparar_grupos_ordena_de_barato_a_caro():
    r = herramientas.comparar_grupos("GLP", "Miraflores, Repsol")
    assert {g["grupo"] for g in r["grupos"]} == {"Repsol", "MIRAFLORES"}
    assert r["grupos"][0]["promedio"] <= r["grupos"][1]["promedio"]
    assert "error" in herramientas.comparar_grupos("GLP", "Surco")


def test_tarjetas_de_promedio_y_de_comparacion():
    est = herramientas.estadisticas("GLP, gasolina regular")
    t = tarjetas.desde({"herramientas": [("estadisticas", {})], "respuesta": "🕒", "resultados": [est]})
    assert t["tipo"] == "estadistica" and t["filas"][0]["promedio"] == "9.00" and "destination" in t["tipico"]["mapa"]
    cmp = herramientas.comparar_grupos("GLP", "Surco, Miraflores")
    t = tarjetas.desde({"herramientas": [("comparar_grupos", {})], "respuesta": "🕒", "resultados": [cmp]})
    assert t["tipo"] == "comparar" and t["grupos"][0]["barato"]["mapa"]


def test_la_gasolina_de_una_lista_se_respeta():
    args = {"combustibles": "GLP, gasohol regular"}
    guardas.respetar_gasolinas_en_lista(args, "promedio de GLP y gasolina regular")
    assert args["combustibles"] == "GLP, gasolina regular"
