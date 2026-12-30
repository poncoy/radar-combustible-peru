"""Herramientas sobre una muestra fija y FICTICIA (sin base de datos)."""
from datetime import datetime, timedelta, timezone

import pytest

from agente import datos, herramientas, precio, rutas

HOY = datetime.now(timezone.utc)
VIEJA = HOY - timedelta(days=40)


def grifo(codigo, lat, valor, fecha=HOY, distrito="LINCE"):
    return (codigo, f"GRIFO {codigo}", distrito, "Av. Prueba 1", lat, -77.035, valor, fecha)


@pytest.fixture(autouse=True)
def muestra(monkeypatch):
    monkeypatch.setenv("AGENTE_SIN_RUTAS", "1")      # ninguna prueba sale a internet
    monkeypatch.setattr(datos, "productos", lambda: [
        ("126", "Gasohol regular", "Galones"), ("127", "Gasohol premium", "Galones"),
        ("49", "GLP vehicular", "Galones")])
    monkeypatch.setattr(datos, "distritos", lambda: [("LINCE", -12.085, -77.035),
                                                     ("SANTIAGO DE SURCO", -12.14, -76.99)])
    monkeypatch.setattr(datos, "precios_de", lambda cod: [
        grifo("A", -12.086, 10.00), grifo("B", -12.095, 8.00),
        grifo("C", -12.087, 5.00, VIEJA), grifo("D", -12.30, 1.00)])
    monkeypatch.setattr(datos, "cambios_de", lambda g, p: [(HOY, 8.0, 8.5, -0.5)])
    monkeypatch.setattr(datos, "corridas", lambda: (HOY - timedelta(hours=2), HOY, HOY))


def test_ordena_por_precio_final_y_deja_antiguos_al_final():
    r = herramientas.buscar_grifos("glp", "lince", limite=10)
    assert [g["grifo"] for g in r["mejor_precio_final"]] == ["GRIFO B", "GRIFO A", "GRIFO C"]
    assert r["mejor_precio_final"][-1]["precio_antiguo"] is True
    assert r["supuestos"] == {"cantidad": 10, "rendimiento_km": 25, "radio_km": 3.0,
                              "origen": "centro del distrito", "trafico": "de ahora",
                              "tiempo_estimado": "no se pudo medir la ruta real"}
    assert r["grifos_en_radio"] == 3          # D está a más de 3 km
    assert [g["grifo"] for g in r["mas_baratos_en_el_distrito"]][0] == "GRIFO D"


@pytest.mark.parametrize("argumentos", [("gasohol", "lince"), ("kerosene", "lince"), ("glp", "cusco")])
def test_sin_datos_o_ambiguo_devuelve_error(argumentos):
    assert "error" in herramientas.buscar_grifos(*argumentos)


def test_alias_de_distrito():
    assert herramientas.buscar_grifos("GLP", "Surco")["distrito"] == "SANTIAGO DE SURCO"


def test_historial_y_estado():
    r = herramientas.historial_precio("B", "glp")
    assert r["cambios"][0]["cambio"] == -0.5 and r["grifo"] == "GRIFO B"
    assert "error" in herramientas.historial_precio("ZZZ", "glp")
    assert herramientas.estado_datos()["horas_desde_ultima_revision"] == pytest.approx(2, abs=0.1)


def test_la_fecha_del_precio_es_la_de_lima():
    noche = datetime(2026, 12, 15, 2, 56, tzinfo=timezone.utc)      # 14/12 a las 21:56 en Lima
    ficha = herramientas._ficha(grifo("A", -12.086, 10.0, noche), noche)
    assert ficha["fecha_precio"] == "2026-12-14"


def test_dia_y_hora_en_lima_con_am_y_pm():
    utc = lambda h, m: datetime(2026, 12, 15, h, m, tzinfo=timezone.utc)
    assert herramientas._dia_y_hora(utc(13, 23)) == "martes 15/12 a las 8:23 AM"
    assert herramientas._dia_y_hora(utc(23, 23)) == "martes 15/12 a las 6:23 PM"
    assert herramientas._dia_y_hora(utc(5, 5)) == "martes 15/12 a las 12:05 AM"
    assert herramientas._dia_y_hora(utc(17, 0)) == "martes 15/12 a las 12:00 PM"


def test_el_historial_da_la_fecha_del_cambio_y_no_la_del_ultimo_reporte():
    r = herramientas.historial_precio("A", "glp")
    assert "fecha_precio" not in r
    assert r["fecha_del_ultimo_cambio"] == r["cambios"][0]["desde_texto"]


# --- comparar_viaje: un grifo caro donde estoy (LINCE) y uno barato lejos (SURCO) ---
LEJOS = (-12.14, -76.99)


@pytest.fixture
def dos_distritos(monkeypatch):
    def poner(precio_lejos):
        monkeypatch.setattr(datos, "precios_de", lambda cod: [
            ("A", "GRIFO CERCA", "LINCE", "Av. 1", -12.085, -77.035, 10.00, HOY),
            ("B", "GRIFO LEJOS", "SANTIAGO DE SURCO", "Av. 2", *LEJOS, precio_lejos, HOY)])
    return poner


def test_viaje_suma_combustible_desgaste_y_tiempo(dos_distritos, monkeypatch):
    dos_distritos(9.50)
    minutos = 20.0
    monkeypatch.setattr(rutas, "minutos_en_vivo", lambda origen, destino, salida=None: minutos)
    r = herramientas.comparar_viaje("glp", "Lince", "Surco", hora=12)
    km = precio.km_por_calles(precio.haversine_km((-12.085, -77.035), LEJOS), herramientas._tramos())
    esperado = precio.costear(9.50, km, 10, 25, precio.UNIDADES["Galones"][2], kmh=km / (minutos / 60))["total"]
    assert r["ir_solo_a_cargar"]["total"] == round(esperado, 2)
    assert r["ir_solo_a_cargar"]["conviene"] is False        # ahorra 50 céntimos, el viaje cuesta más
    assert r["si_igual_vas_para_alla"] ["conviene"] is True  # de paso sí
    assert r["si_igual_vas_para_alla"]["ahorras"] == 5.0


def test_el_peaje_se_suma_y_puede_dar_vuelta_la_decision(dos_distritos):
    dos_distritos(1.00)
    sin = herramientas.comparar_viaje("glp", "Lince", "Surco")["ir_solo_a_cargar"]
    assert sin["conviene"] is True
    tope = sin["peaje_maximo_para_que_convenga"]
    con = herramientas.comparar_viaje("glp", "Lince", "Surco", peaje=tope + 5)["ir_solo_a_cargar"]
    assert con["total"] == pytest.approx(sin["total"] + tope + 5, abs=0.01)
    assert con["conviene"] is False and con["pierdes"] == pytest.approx(5, abs=0.02)


def test_viaje_al_mismo_distrito_o_desconocido_da_error(dos_distritos):
    dos_distritos(9.0)
    assert "error" in herramientas.comparar_viaje("glp", "Lince", "lince")
    assert "error" in herramientas.comparar_viaje("glp", "Lince", "Cusco")


def test_con_un_lugar_conocido_usa_ruta_real_y_trafico(dos_distritos, monkeypatch):
    dos_distritos(9.50)
    monkeypatch.setattr(rutas, "ubicar", lambda lugar, distrito, centro: (-12.09, -77.03))
    monkeypatch.setattr(rutas, "medir", lambda origen, destinos: [(12.0, 20.0)] * len(destinos))
    monkeypatch.setattr(rutas, "minutos_en_vivo", lambda origen, destino, salida=None: 25.0)
    r = herramientas.comparar_viaje("glp", "Lince", "Surco", lugar_actual="mi esquina", hora=19)
    ir = r["ir_solo_a_cargar"]
    assert r["supuestos"]["origen"] == "mi esquina"
    assert ir["km_de_ida"] == 12.0 and ir["minutos_ida_vuelta"] == 50
    assert "minutos_ida_vuelta_sin_trafico" not in ir
    monkeypatch.setattr(rutas, "minutos_en_vivo", lambda origen, destino, salida=None: None)
    sin = herramientas.comparar_viaje("glp", "Lince", "Surco", lugar_actual="mi esquina", hora=19)
    assert sin["ir_solo_a_cargar"]["minutos_ida_vuelta"] is None


def test_desde_el_centro_del_distrito_tambien_usa_la_ruta_real(monkeypatch):
    monkeypatch.setattr(rutas, "medir", lambda origen, destinos: [(12.0, 20.0)] * len(destinos))
    r = herramientas.buscar_grifos("glp", "Lince", hora=19)
    assert r["supuestos"]["origen"] == "centro del distrito" and "tiempo_estimado" not in r["supuestos"]
    mejor = r["mejor_precio_final"][0]
    assert mejor["km_por_calles"] == 12.0 and mejor["minutos_ida_vuelta"] is None   # sin clave: sin minutos


def test_gasohol_y_gasolina_son_el_mismo_producto(monkeypatch):
    monkeypatch.setattr(datos, "productos", lambda: [("127", "Gasolina premium", "Galones")])
    for dicho in ("gasohol premium", "gasolina premium", "125"):
        assert herramientas._combustible(dicho)[0] == "127"


def test_si_no_encuentra_el_lugar_usa_el_centro_y_lo_dice(monkeypatch):
    monkeypatch.setattr(rutas, "ubicar", lambda *a: None)
    r = herramientas.buscar_grifos("glp", "Lince", lugar="sitio que no existe")
    assert r["supuestos"]["origen"] == "centro del distrito"
    assert r["supuestos"]["lugar_no_encontrado"] == "sitio que no existe"


def test_mas_baratos_de_todo_lima_ordena_y_deja_antiguos_al_final(monkeypatch):
    viejo = HOY - timedelta(days=400)
    monkeypatch.setattr(datos, "precios_de", lambda cod: [
        ("1", "CARO", "LINCE", "AV 1", -12.08, -77.03, 9.0, HOY),
        ("2", "VIEJO", "ATE", "AV 2", -12.02, -76.91, 5.0, viejo),
        ("3", "BARATO", "COMAS", "AV 3", -11.93, -77.05, 7.0, HOY)])
    r = herramientas.mas_baratos_lima("GLP")
    assert [g["grifo"] for g in r["mas_baratos_en_lima_y_callao"]] == ["BARATO", "CARO", "VIEJO"]


def _grupo(precios):
    return [{"n": n, "precio_antiguo": False, "_valor": p, "_punto": (i, 0), "_libre": 5.0,
             **herramientas._costear_ruta(p, 2.0, None, 10, 30, 0.26)} for i, (n, p) in enumerate(precios.items())]


def _ordenar(monkeypatch, minutos, mostrar=3):
    monkeypatch.setattr(rutas, "minutos_en_vivo", lambda origen, destino, salida=None: minutos(destino[0]))
    grupo = _grupo({"A": 15.0, "B": 15.1, "C": 15.2, "D": 15.3})
    herramientas._ordenar_con_trafico((9, 9), grupo, mostrar, 10, 30, 0.26, None)
    return grupo


def test_un_grifo_sin_medir_no_gana_por_no_pagar_tiempo(monkeypatch):
    grupo = _ordenar(monkeypatch, lambda i: 12.0)
    assert [g["n"] for g in grupo] == ["A", "B", "C", "D"]
    assert grupo[3]["tiempo_supuesto"] and grupo[3]["minutos_ida_vuelta"] is None


def test_con_atasco_el_primero_baja_y_se_mide_al_que_sube(monkeypatch):
    grupo = _ordenar(monkeypatch, lambda i: 40.0 if i == 0 else 12.0)
    assert [g["n"] for g in grupo] == ["B", "C", "D", "A"]
    assert all(g["minutos_ida_vuelta"] == pytest.approx(24) for g in grupo[:3])


def test_sin_tomtom_no_se_cobra_tiempo_a_ninguno(monkeypatch):
    grupo = _ordenar(monkeypatch, lambda i: None)
    assert all(g["minutos_ida_vuelta"] is None and "tiempo_supuesto" not in g for g in grupo)


def test_la_hora_dicha_es_la_proxima_vez_que_sea_esa_hora():
    ahora = datetime(2026, 12, 30, 15, 20, tzinfo=herramientas.LIMA)
    assert herramientas._salida(19, ahora).isoformat() == "2026-12-30T19:00:00-05:00"
    assert herramientas._salida(8, ahora).isoformat() == "2026-12-31T08:00:00-05:00"
    assert herramientas._salida(15, ahora) is None and herramientas._salida(-1, ahora) is None


def test_avisa_si_solo_se_midio_un_lado(dos_distritos, monkeypatch):
    dos_distritos(9.50)
    llamadas = []
    def minutos(origen, destino, salida=None):
        llamadas.append(salida)
        return 10.0 if len(llamadas) == 1 else None
    monkeypatch.setattr(rutas, "minutos_en_vivo", minutos)
    assert herramientas.comparar_viaje("glp", "Lince", "Surco")["trafico_solo_en_un_lado"] is True
