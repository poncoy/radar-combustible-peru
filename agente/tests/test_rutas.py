"""Ajuste por tráfico y tolerancia a fallos de los servicios de mapas. Sin internet."""
from datetime import datetime

import pytest

from agente import rutas


def test_sin_clave_de_tomtom_no_hay_minutos(monkeypatch):
    monkeypatch.delenv("TOMTOM_KEY", raising=False)
    rutas._vivos.clear()
    assert rutas.minutos_en_vivo((-12.0, -77.0), (-12.1, -77.0)) is None


def test_minutos_en_vivo_vienen_de_tomtom(monkeypatch):
    monkeypatch.delenv("AGENTE_SIN_RUTAS", raising=False)
    monkeypatch.setenv("TOMTOM_KEY", "clave-de-prueba")
    rutas._vivos.clear()
    pedidos = []
    def falso(url):
        pedidos.append(url)
        return {"routes": [{"summary": {"travelTimeInSeconds": 1380}}]}
    monkeypatch.setattr(rutas, "_json", falso)
    assert rutas.minutos_en_vivo((-12.0, -77.0), (-12.1, -77.0)) == 23
    assert "traffic=true" in pedidos[0] and "clave-de-prueba" in pedidos[0]


def test_si_el_servicio_falla_devuelve_none(monkeypatch):
    monkeypatch.delenv("AGENTE_SIN_RUTAS", raising=False)
    def caido(url):
        raise TimeoutError
    monkeypatch.setattr(rutas, "_json", caido)
    assert rutas.medir((-12.0, -77.0), [(-12.1, -77.0)]) is None
    assert rutas.ubicar("un sitio", "LINCE", (-12.08, -77.03)) is None


def test_descarta_un_lugar_con_el_mismo_nombre_pero_lejos(monkeypatch):
    monkeypatch.delenv("AGENTE_SIN_RUTAS", raising=False)
    monkeypatch.setattr(rutas, "_json", lambda url: [{"lat": "-16.40", "lon": "-71.53"}])
    assert rutas.ubicar("plaza lejana", "LINCE", (-12.08, -77.03)) is None


def test_el_trafico_vence_a_los_5_minutos_y_las_fallas_no_se_guardan(monkeypatch):
    monkeypatch.delenv("AGENTE_SIN_RUTAS", raising=False)
    monkeypatch.setenv("TOMTOM_KEY", "clave-de-prueba")
    rutas._vivos.clear()
    reloj, segundos = [0.0], [600]
    monkeypatch.setattr(rutas.time, "monotonic", lambda: reloj[0])
    def falso(url):
        if segundos[0] is None:
            raise OSError
        return {"routes": [{"summary": {"travelTimeInSeconds": segundos[0]}}]}
    monkeypatch.setattr(rutas, "_json", falso)
    pedir = lambda: rutas.minutos_en_vivo((-12.0, -77.0), (-12.1, -77.0))
    assert pedir() == 10
    reloj[0], segundos[0] = 240, 1800
    assert pedir() == 10
    reloj[0] = 301
    assert pedir() == 30
    reloj[0], segundos[0] = 700, None
    assert pedir() is None
    segundos[0] = 900
    assert pedir() == 15


def test_con_salida_pide_esa_hora_y_no_la_mezcla_con_ahora(monkeypatch):
    monkeypatch.delenv("AGENTE_SIN_RUTAS", raising=False)
    monkeypatch.setenv("TOMTOM_KEY", "clave-de-prueba")
    rutas._vivos.clear()
    pedidos = []
    def falso(url):
        pedidos.append(url)
        return {"routes": [{"summary": {"travelTimeInSeconds": 1800 if "departAt" in url else 600}}]}
    monkeypatch.setattr(rutas, "_json", falso)
    siete = datetime.fromisoformat("2026-12-30T19:00:00-05:00")
    assert rutas.minutos_en_vivo((-12.0, -77.0), (-12.1, -77.0)) == 10
    assert rutas.minutos_en_vivo((-12.0, -77.0), (-12.1, -77.0), siete) == 30
    assert "departAt=2026-12-30T19%3A00%3A00-05%3A00" in pedidos[1]
