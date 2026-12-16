"""Ajuste por tráfico y tolerancia a fallos de los servicios de mapas. Sin internet."""
import pytest

from agente import rutas


@pytest.mark.parametrize("hora, franja", [(8, "punta"), (19, "punta"), (11, "dia"), (21, "dia"),
                                          (23, "noche"), (3, "noche")])
def test_franjas(hora, franja):
    assert rutas.franja(hora) == franja


def test_en_punta_tarda_mas_que_de_noche_y_un_viaje_corto_no_recibe_toda_la_base():
    assert rutas.minutos_con_trafico(30, 19) > rutas.minutos_con_trafico(30, 11) > rutas.minutos_con_trafico(30, 23)
    assert rutas.minutos_con_trafico(1, 19) < 5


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
