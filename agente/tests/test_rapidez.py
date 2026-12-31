"""Las cuatro mejoras de velocidad: menos llamadas a la IA, precios listos, segundo intento y tráfico a la vez."""
import asyncio
import contextlib
import time

import pytest

from agente import datos, herramientas, redaccion, rutas

GRIFO = {"codigo_grifo": "1", "grifo": "GRIFO UNO SAC", "direccion": "AV. UNO 123", "distrito": "LINCE",
         "precio_surtidor": 7.9, "precio_final": 8.75, "minutos_ida_vuelta": 30, "precio_antiguo": False,
         "fecha_precio_texto": "miércoles 30/12"}


def busqueda(**cambios):
    return {"combustible": "GLP", "unidad": "Galones", "distrito": "LINCE", "datos_actualizados": "miércoles 30/12 a las 2:23 AM",
            "supuestos": {"cantidad": 10, "rendimiento_km": 25, "radio_km": 3.0, "origen": "centro del distrito",
                          "trafico": "de ahora"},
            "mejor_precio_final": [{**GRIFO, **cambios}], "mas_baratos_en_el_distrito": [{**GRIFO, **cambios}]}


@pytest.mark.parametrize("pregunta, empieza", [
    ("¿Dónde me conviene cargar GLP en Lince?", "⛽ Te conviene **GRIFO UNO SAC**"),
    ("¿Dónde me conviene cargar GLP en Lince si voy a las 7 p. m.?", "⛽ Te conviene"),
    ("Quiero 15 galones de GLP cerca de Lince a las 7 de la noche", "⛽ Te conviene"),
    ("¿Cuál es el GLP más barato en Lince?", "⛽ El más barato en Lince"),
])
def test_las_preguntas_comunes_se_redactan_sin_ia(pregunta, empieza):
    texto = redaccion.redactar(pregunta, "buscar_grifos", busqueda())
    assert texto.startswith(empieza) and texto.endswith("🕒 Actualizado: miércoles 30/12 a las 2:23 AM")


@pytest.mark.parametrize("pregunta", [
    "¿Dónde me conviene cargar GLP en Lince si pago peaje?",
    "¿Dónde me conviene cargar GLP en Lince con 50 soles?",
    "¿Dónde me conviene cargar GLP en Lince si somos 4 pasajeros?",
    "¿Cuál es el grifo de GLP más cerca en Lince?",
    "¿Dónde conviene y cuál es el más barato de GLP en Lince?",
    "¿Me conviene GLP en Lince o en Surco?",
    "¿Dónde me conviene cargar GLP en Lince mañana?",
    "¿Cuál es el GLP más caro en Lince?",
])
def test_si_la_pregunta_trae_algo_mas_la_redacta_el_modelo(pregunta):
    assert redaccion.redactar(pregunta, "buscar_grifos", busqueda()) is None


def test_no_inventa_minutos_y_deja_al_modelo_los_precios_antiguos():
    q = "¿Dónde me conviene cargar GLP en Lince?"
    sin = redaccion.redactar(q, "buscar_grifos", busqueda(minutos_ida_vuelta=None))
    assert "Sin datos de tráfico" in sin and " min " not in sin
    assert "demora parecida" in redaccion.redactar(q, "buscar_grifos", busqueda(minutos_ida_vuelta=None, tiempo_supuesto=True))
    assert redaccion.redactar(q, "buscar_grifos", busqueda(precio_antiguo=True)) is None
    assert redaccion.redactar(q, "buscar_grifos", {"error": "x"}) is None


def test_la_precarga_usa_una_sola_conexion_y_no_se_repite(monkeypatch):
    conexiones = []

    class Falsa:
        def execute(self, sql, parametros=()):
            self.filas = [("49", "GLP", "Galones"), ("131", "GNV", "Metros Cúbicos")] if "silver.producto" in sql else [(None,) * 3] if "ops.corrida" in sql else []
            return self

        def fetchmany(self, tope):
            return self.filas

    @contextlib.contextmanager
    def conectar():
        conexiones.append(1)
        yield Falsa()
    monkeypatch.setattr(datos, "_cache", {})
    monkeypatch.setattr(datos, "_conectar", conectar)
    datos.precargar()
    datos.precargar()
    assert datos.precios_de("49") == [] and len(datos.productos()) == 2 and len(conexiones) == 1


def _modelo(monkeypatch, *esperas):
    adk = pytest.importorskip("google.adk.models.google_llm")
    from google.adk.models.llm_request import LlmRequest

    from agente import agent
    pedidos, cancelados = [], []

    async def falso(self, llm_request, stream=False):
        n = len(pedidos)
        pedidos.append(1)
        try:
            await asyncio.sleep(abs(esperas[n]))
        except asyncio.CancelledError:
            cancelados.append(n)
            raise
        if esperas[n] < 0:
            raise ValueError("caído")
        yield n
    monkeypatch.setattr(adk.Gemini, "generate_content_async", falso)
    monkeypatch.setattr(agent, "SEGUNDOS_PARA_RESPALDO", 0.05)

    async def correr():
        return [r async for r in agent.root_agent.model.generate_content_async(LlmRequest())]
    return correr, pedidos, cancelados


def test_el_segundo_intento_solo_sale_si_el_primero_tarda(monkeypatch):
    correr, pedidos, _ = _modelo(monkeypatch, 0)
    assert asyncio.run(correr()) == [0] and len(pedidos) == 1
    correr, pedidos, cancelados = _modelo(monkeypatch, 5, 0.01)
    assert asyncio.run(correr()) == [1] and cancelados == [0]


def test_si_un_intento_falla_se_espera_al_otro(monkeypatch):
    correr, _, _ = _modelo(monkeypatch, 0.2, -0.01)
    assert asyncio.run(correr()) == [0]
    correr, _, _ = _modelo(monkeypatch, -0.1, -0.1)
    with pytest.raises(ValueError):
        asyncio.run(correr())


def test_los_primeros_se_miden_a_la_vez(monkeypatch):
    def lento(origen, destino, salida=None):
        time.sleep(0.2)
        return 10.0
    monkeypatch.setattr(rutas, "minutos_en_vivo", lento)
    grupo = [{"grifo": i, "precio_antiguo": False, "total": 80 + i, "_valor": 8 + i / 10, "_punto": (i, 0),
              "_libre": 5.0, "km_por_calles": 2.0} for i in range(3)]
    inicio = time.perf_counter()
    herramientas._ordenar_con_trafico((0, 0), grupo, 3, 10, 25, 0.5, None)
    assert time.perf_counter() - inicio < 0.4 and all("_vivo" in g for g in grupo)
