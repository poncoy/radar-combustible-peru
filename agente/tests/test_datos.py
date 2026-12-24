"""Gasolina y gasohol del mismo tipo se juntan: manda el precio más reciente. Sin base de datos."""
from datetime import datetime, timedelta, timezone

from agente import datos

HOY = datetime(2026, 12, 23, 17, tzinfo=timezone.utc)
ANTES = HOY - timedelta(days=13)


def fila(grifo, valor, fecha):
    return (grifo, f"GRIFO {grifo}", "RIMAC", "Av. 1", -12.0, -77.0, valor, fecha)


FILAS = {"127": [fila("A", 22.59, HOY), fila("B", 23.00, ANTES), fila("C", 21.00, HOY)],
         "125": [fila("A", 22.65, ANTES), fila("B", 23.10, HOY), fila("C", 21.50, HOY), fila("D", 20.00, ANTES)]}


def test_manda_el_precio_mas_reciente(monkeypatch):
    monkeypatch.setattr(datos, "_filas_de", lambda cod: FILAS[cod])
    precios = {f[0]: f[6] for f in datos.precios_de("127")}
    assert precios == {"A": 22.59, "B": 23.10, "C": 21.00, "D": 20.00}      # empate: queda el gasohol


def test_el_catalogo_muestra_una_sola_regular_y_una_sola_premium(monkeypatch):
    monkeypatch.setattr(datos, "_consultar", lambda sql, p=(): [
        (c, f"nombre {c}", "Galones") for c in ("124", "125", "126", "127", "49")])
    assert [(c, n) for c, n, _u in datos.productos()] == [
        ("126", "Gasolina regular"), ("127", "Gasolina premium"), ("49", "nombre 49")]


def test_el_historial_es_el_del_codigo_que_se_muestra(monkeypatch):
    pedidos = []
    monkeypatch.setattr(datos, "_filas_de", lambda cod: FILAS[cod])
    monkeypatch.setattr(datos, "_consultar", lambda sql, p=(): pedidos.append(p) or [])
    datos.cambios_de("B", "127")
    datos.cambios_de("A", "127")
    assert pedidos == [("B", "125"), ("A", "127")]
