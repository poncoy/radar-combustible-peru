import pytest

from agente import guardas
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


@pytest.mark.parametrize("pregunta, entra, sale", [
    ("Gasolina regular", "gasohol regular", "gasolina regular"),
    ("gasohol premium en Lince", "gasolina premium", "gasohol premium"),
    ("antes dije gasohol regular\nSu mensaje de ahora:\nGasolina premium", "gasohol regular", "gasolina premium"),
    ("GLP en Comas", "GLP", "GLP"),
])
def test_gasolina_no_se_cambia_por_gasohol(pregunta, entra, sale):
    from agente.guardas import respetar_gasolina_o_gasohol
    args = {"combustible": entra}
    respetar_gasolina_o_gasohol(args, pregunta)
    assert args["combustible"] == sale


@pytest.mark.parametrize("pregunta, falta", [
    ("la gasolina más cara de Lima", True), ("gasohol en Lince", True),
    ("gasolina premium", False), ("gasolina de 95", False), ("GLP en Comas", False),
    ("la gasolina más cara\nSu mensaje de ahora:\nGasolina regular", False),
])
def test_gasolina_a_secas_se_pregunta(pregunta, falta):
    from agente.guardas import falta_tipo_de_gasolina
    assert falta_tipo_de_gasolina(pregunta) is falta


def test_cifra_inventada_se_detecta():
    resultados = [{"promedio": 9.0}]
    assert guardas.cifras_inventadas("Promedio S/ 9.00", resultados, ["x"]) == []
    assert guardas.cifras_inventadas("Promedio S/ 2.76", [{"error": "no hay"}], ["x"]) == ["cifra S/ 2.76"]


def test_el_historial_no_cambia_el_combustible_de_ahora():
    texto = "Lo que la persona escribió antes:\n- promedio de gasolina regular\nSu mensaje de ahora:\n¿GNV en Surco o Chorrillos?"
    args = {"combustible": "GNV"}
    guardas.respetar_gasolina_o_gasohol(args, guardas.mensaje_de_ahora(texto))
    assert args["combustible"] == "GNV"
