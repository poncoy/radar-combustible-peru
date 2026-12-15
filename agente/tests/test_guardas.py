import pytest

from agente.guardas import quitar_numeros_inventados


@pytest.mark.parametrize("pregunta, entra, sale", [
    ("Soy colectivero, son las 7 pm, le meto 8 galones", {"galones": 8, "rendimiento": 10}, {"galones": 8, "rendimiento": 0}),
    ("mi carro hace 38 km por galón", {"rendimiento": 38}, {"rendimiento": 38}),
    ("¿dónde lleno GLP en Lince?", {"galones": 15, "rendimiento": 40}, {"galones": 0, "rendimiento": 0}),
    ("quiero 7,5 galones", {"galones": 7.5}, {"galones": 7.5}),
    ("hay peaje en el camino", {"peaje": 12}, {"peaje": 0}),
    ("el peaje me sale 6.60", {"peaje": 6.6}, {"peaje": 6.6}),
    ("GNV en Comas", {"distrito": "Comas"}, {"distrito": "Comas"}),
])
def test_solo_pasan_los_numeros_que_dio_el_usuario(pregunta, entra, sale):
    quitar_numeros_inventados(entra, pregunta)
    assert entra == sale
