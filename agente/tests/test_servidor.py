"""El servidor de la página, sin llamar al modelo."""
import json

from agente import preguntar, servidor


def _cuerpo(texto):
    return json.dumps({"pregunta": texto}).encode()


def test_rechaza_preguntas_vacias_largas_o_mal_formadas():
    for cuerpo in (b"", b"no es json", b"[]", _cuerpo("   "), _cuerpo("a" * 301), _cuerpo(5)):
        assert servidor.responder(cuerpo)[0] == 400


def test_devuelve_respuesta_y_metricas(monkeypatch):
    async def falso(texto, anteriores):
        return {"respuesta": "S/ 8.62", "herramientas": [("buscar_grifos", {})], "resultados": [{"precio": 8.62}], "segundos": 2.0,
                "tokens_entrada": 100, "tokens_salida": 20, "costo_usd": 0.0001}
    monkeypatch.setattr(preguntar, "preguntar", falso)
    assert servidor.responder(_cuerpo("GLP en Lince")) == (200, {
        "respuesta": "S/ 8.62", "herramientas": ["buscar_grifos"], "segundos": 2.0,
        "tokens": 120, "costo_usd": 0.0001})


def test_un_fallo_del_agente_no_expone_detalles(monkeypatch):
    async def roto(texto, anteriores):
        raise RuntimeError("postgresql://usuario:secreto@host/db")
    monkeypatch.setattr(preguntar, "preguntar", roto)
    estado, datos = servidor.responder(_cuerpo("GLP en Lince"))
    assert estado == 502 and "secreto" not in json.dumps(datos)


def test_pasa_solo_los_ultimos_tres_mensajes_anteriores(monkeypatch):
    vistos = []

    async def falso(texto, anteriores):
        vistos.append(anteriores)
        return {"respuesta": "ok", "herramientas": [], "resultados": [], "segundos": 0, "tokens_entrada": 0,
                "tokens_salida": 0, "costo_usd": 0}

    monkeypatch.setattr(servidor.preguntar, "preguntar", falso)
    cuerpo = json.dumps({"pregunta": "GLP", "anteriores": ["a", "b", "c", "d"]}).encode()
    assert servidor.responder(cuerpo)[0] == 200
    assert vistos == [["b", "c", "d"]]


def test_descarta_respuesta_con_cifras_inventadas(monkeypatch):
    async def inventa(texto, anteriores):
        return {"respuesta": "Surco S/ 2.76", "herramientas": [("comparar_grupos", {})], "resultados": [{"error": "x"}],
                "segundos": 1, "tokens_entrada": 1, "tokens_salida": 1, "costo_usd": 0}
    monkeypatch.setattr(preguntar, "preguntar", inventa)
    estado, cuerpo = servidor.responder(_cuerpo("compara"))
    assert estado == 200 and "2.76" not in cuerpo["respuesta"]
