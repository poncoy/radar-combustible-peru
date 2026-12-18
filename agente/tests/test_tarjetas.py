from datetime import datetime

from agente import datos, herramientas, tarjetas

AHORA = datetime(2026, 12, 17, 9, tzinfo=herramientas.LIMA)


def _resultado():
    ficha = {"codigo_grifo": "1", "grifo": "ESTACION DE SERVICIOS LA PUNTA E.I.R.L.", "distrito": "LA MOLINA",
             "direccion": "AV. X", "precio_surtidor": 10.63, "precio_antiguo": False}
    return {"herramientas": [("mas_caros", {})], "respuesta": "x\n🕒 Actualizado",
            "resultados": [{"combustible": "GLP", "donde": "Lima y Callao", "mas_caros": [ficha]}]}


def test_nombre_corto():
    assert tarjetas.nombre_corto("ESTACION DE SERVICIOS LA PUNTA E.I.R.L.") == "La Punta"
    assert tarjetas.nombre_corto("JEROT S.A.C.") == "Jerot"


def test_arma_la_tarjeta(monkeypatch):
    monkeypatch.setattr(herramientas, "_combustible", lambda _t: ("49", "GLP", "galon"))
    monkeypatch.setattr(herramientas, "_ahora", lambda: AHORA)
    monkeypatch.setattr(datos, "precios_de", lambda _c: [("1", "UNO", "LA MOLINA", "AV. X", -12.07, -76.95, 10.63, AHORA)])
    t = tarjetas.desde(_resultado())
    assert t["titulo"] == "💸 El más caro de Lima"
    assert t["grifos"][0]["precio"] == "10.63"
    assert "destination=-12.07%2C-76.95" in t["grifos"][0]["mapa"]


def test_sin_tarjeta_si_hay_error_o_es_pregunta():
    assert tarjetas.desde({**_resultado(), "resultados": [{"error": "falta combustible"}]}) is None
    assert tarjetas.desde({**_resultado(), "respuesta": "¿Qué combustible usas?"}) is None


def test_empate_trae_a_todos_los_que_cobran_igual(monkeypatch):
    filas = [(str(i), "GLOBAL FUEL S.A.", "SAN ISIDRO", f"AV. {i}", -12.1, -77.0, 10.63, AHORA) for i in range(1, 5)]
    filas.append(("9", "OTRO", "ATE", "AV. 9", -12.0, -76.9, 9.0, AHORA))
    monkeypatch.setattr(herramientas, "_ahora", lambda: AHORA)
    monkeypatch.setattr(herramientas, "_combustible", lambda _t: ("49", "GLP", "galon"))
    monkeypatch.setattr(datos, "precios_de", lambda _c: filas)
    assert len(tarjetas.desde(_resultado())["empate"]) == 4


def test_sin_empate_si_solo_uno_tiene_ese_precio(monkeypatch):
    monkeypatch.setattr(herramientas, "_ahora", lambda: AHORA)
    monkeypatch.setattr(herramientas, "_combustible", lambda _t: ("49", "GLP", "galon"))
    monkeypatch.setattr(datos, "precios_de", lambda _c: [("1", "UNO", "ATE", "AV. 1", -12.0, -76.9, 10.63, AHORA)])
    assert tarjetas.desde(_resultado())["empate"] == []
