"""El precio final en Python debe ser igual al de la web: se ejecuta web/app.js con Node."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from agente import precio, rutas

RAIZ = Path(__file__).resolve().parents[2]
APP = (RAIZ / "web" / "app.js").read_text()
HTML = (RAIZ / "web" / "index.html").read_text()
FACTOR = json.loads((RAIZ / "analisis" / "factor_rodeo.json").read_text())


def _bloque(inicio: str, fin: str) -> str:
    desde = APP.index(inicio)
    return APP[desde:APP.index(fin, desde) + len(fin)]


def _linea(inicio: str) -> str:
    return _bloque(inicio, "\n")


@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node")
def test_mismo_resultado_que_la_web():
    casos = [{"precio": p, "recta": d, "cantidad": c, "rendimiento": r, "unidad": u, "origen": o, "destino": x,
              "libre": libre, "hora": hora}
             for p, d, c, r, u, o, x, libre, hora in [
                 (9.09, 0.4, 10, 25, "Galones", [-12.0849, -77.0345], [-12.1391, -77.0211], 2.0, 8),
                 (16.5, 2.2, 10, 30, "Galones", [-12.0464, -77.0428], [-12.0464, -77.0428], 6.5, 12),
                 (1.89, 4.9, 12, 10, "Metros Cúbicos", [-12.12, -77.03], [-11.99, -77.06], None, 23),
                 (14.2, 12.0, 25, 40, "Galones", [-12.2, -76.9], [-12.0, -77.1], 25.0, 19)]]
    js = "\n".join([
        "const estado = { datos: { meta: { factor_rodeo: " + json.dumps(FACTOR) + " } }, params: {} };",
        _bloque("const UNIDADES = {", "\n};"), _linea("const TRAFICO = "), _linea("const RUTA_MAS_CORTA_MEDIDA = "),
        _linea("const KMH_PROMEDIO = "), _bloque("function minutosConTrafico(", "\n}"),
        _bloque("function franjaDeHora(", "\n}"),
        "function velocidadLibre() { return 39; }",
        _bloque("function haversineKm(", "\n}"), _bloque("function kmPorCalles(", "\n}"),
        _bloque("function costear(", "\n}"),
        "let unidad; function unidadActual() { return UNIDADES[unidad]; }",
        f"""console.log(JSON.stringify({json.dumps(casos)}.map((c) => {{
              unidad = c.unidad;
              estado.params = {{ cantidad: c.cantidad, rendimiento: c.rendimiento, valorHora: {precio.VALOR_HORA},
                desgasteKm: {precio.DESGASTE_KM}, extraAntiguedad: {precio.EXTRA_ANTIGUEDAD},
                escenario: {{ franja: franjaDeHora(c.hora) }} }};
              const km = kmPorCalles(c.recta);
              const r = costear(c.precio, km, c.libre ?? undefined);
              return [haversineKm(c.origen, c.destino), km, r.total, r.precioFinal];
            }})));"""])
    web = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    for caso, (distancia, km, total, final) in zip(casos, web):
        mio_km = precio.km_por_calles(caso["recta"], FACTOR["por_tramo"])
        libre = caso["libre"] if caso["libre"] is not None else mio_km / 39 * 60
        minutos = rutas.minutos_con_trafico(libre, caso["hora"])
        mio = precio.costear(caso["precio"], mio_km, caso["cantidad"], caso["rendimiento"],
                             precio.UNIDADES[caso["unidad"]][2], kmh=mio_km / (minutos / 60))
        assert precio.haversine_km(caso["origen"], caso["destino"]) == pytest.approx(distancia)
        assert mio_km == pytest.approx(km)
        assert mio["total"] == pytest.approx(total)
        assert mio["precio_final"] == pytest.approx(final)


def test_valores_iniciales_iguales_al_formulario():
    for unidad, (cantidad, rendimiento, ralenti) in precio.UNIDADES.items():
        bloque = APP[APP.index(f'"{unidad}": {{'):]
        hallado = re.search(r"c: (\d+), r: (\d+), ralenti: ([\d.]+)", bloque)
        assert (int(hallado[1]), int(hallado[2]), float(hallado[3])) == (cantidad, rendimiento, ralenti)
    assert f'"49": {{ r: {precio.RENDIMIENTO_PROPIO["49"]},' in APP
    assert float(re.search(r'id="desgaste"[^>]*value="([\d.]+)"', HTML)[1]) == precio.DESGASTE_KM
    assert float(re.search(r'id="valor-hora"[^>]*value="([\d.]+)"', HTML)[1]) == precio.VALOR_HORA
    assert f'<option value="{precio.EXTRA_ANTIGUEDAD}" data-corto="5–10 años" selected>' in HTML
    assert f'<option value="{int(precio.RADIO_KM)}" selected>' in HTML
