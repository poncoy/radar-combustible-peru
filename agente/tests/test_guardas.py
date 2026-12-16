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


@pytest.mark.parametrize("pregunta, entra, sale", [
    ("estoy en Surco por la cruceta", {"lugar_actual": "La Cruceta"}, {"lugar_actual": "La Cruceta"}),
    ("estoy en Surco", {"lugar": "Óvalo Higuereta"}, {"lugar": ""}),
    ("son las 7 pm por Ate", {"hora": 19}, {"hora": 19}),
    ("¿dónde lleno en Ate?", {"hora": 19}, {"hora": -1}),
])
def test_lugar_y_hora_solo_si_los_escribio(pregunta, entra, sale):
    from agente.guardas import quitar_lugar_u_hora_inventados
    quitar_lugar_u_hora_inventados(entra, pregunta)
    assert entra == sale


def test_detecta_si_la_persona_nombro_un_combustible():
    from agente.guardas import dijo_combustible
    assert not dijo_combustible("¿Cuál es el grifo más barato en Surco?")
    assert not dijo_combustible("Dame el más barato de todo Lima")
    for texto in ("Glp", "diésel en Ate", "el más barato de gap", "gasolina de 95", "¿y el GNV?"):
        assert dijo_combustible(texto), texto
