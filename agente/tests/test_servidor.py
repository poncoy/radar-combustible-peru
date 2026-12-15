"""El servidor de la página, sin llamar al modelo."""
import json

from agente import preguntar, servidor


def _cuerpo(texto):
    return json.dumps({"pregunta": texto}).encode()


def test_rechaza_preguntas_vacias_largas_o_mal_formadas():
    for cuerpo in (b"", b"no es json", b"[]", _cuerpo("   "), _cuerpo("a" * 301), _cuerpo(5)):
        assert servidor.responder(cuerpo)[0] == 400


def test_devuelve_respuesta_y_metricas(monkeypatch):
    async def falso(texto):
        return {"respuesta": "S/ 8.62", "herramientas": [("buscar_grifos", {})], "segundos": 2.0,
                "tokens_entrada": 100, "tokens_salida": 20, "costo_usd": 0.0001}
    monkeypatch.setattr(preguntar, "preguntar", falso)
    assert servidor.responder(_cuerpo("GLP en Lince")) == (200, {
        "respuesta": "S/ 8.62", "herramientas": ["buscar_grifos"], "segundos": 2.0,
        "tokens": 120, "costo_usd": 0.0001})


def test_un_fallo_del_agente_no_expone_detalles(monkeypatch):
    async def roto(texto):
        raise RuntimeError("postgresql://usuario:secreto@host/db")
    monkeypatch.setattr(preguntar, "preguntar", roto)
    estado, datos = servidor.responder(_cuerpo("GLP en Lince"))
    assert estado == 502 and "secreto" not in json.dumps(datos)
