"""Las 3 herramientas del agente. Devuelven datos; el modelo solo los redacta."""
import json
import unicodedata
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from agente import datos, precio
from src import config

LIMA = ZoneInfo(config.ZONA_HORARIA)
_FACTOR = Path(__file__).parent.parent / "analisis" / "factor_rodeo.json"
ALIAS_COMBUSTIBLE = {"glp": "49", "gnv": "131"}
ALIAS_DISTRITO = {"SURCO": "SANTIAGO DE SURCO", "MAGDALENA": "MAGDALENA DEL MAR",
                  "SJL": "SAN JUAN DE LURIGANCHO", "SJM": "SAN JUAN DE MIRAFLORES",
                  "SMP": "SAN MARTIN DE PORRES"}


def _plano(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sin_tildes.upper().split())


def _tramos() -> list[dict] | None:
    return json.loads(_FACTOR.read_text())["por_tramo"] if _FACTOR.exists() else None


def _ahora() -> datetime:      # aparte para poder congelar la fecha en la evaluación
    return datetime.now(LIMA)


def _combustible(texto: str) -> tuple[str, str, str] | None:
    """Devuelve (código, nombre, unidad) solo si no hay ambigüedad."""
    catalogo = datos.productos()
    buscado = _plano(texto)
    codigo = ALIAS_COMBUSTIBLE.get(texto.strip().lower(), texto.strip())
    exactos = [p for p in catalogo if p[0] == codigo or _plano(p[1]) == buscado]
    if exactos:
        return exactos[0]
    parecidos = [p for p in catalogo if buscado and buscado in _plano(p[1])]
    return parecidos[0] if len(parecidos) == 1 else None


def _distrito(texto: str, lista: list[tuple]) -> tuple | None:
    buscado = ALIAS_DISTRITO.get(_plano(texto), _plano(texto))
    por_nombre = {_plano(d[0]): d for d in lista}
    return por_nombre.get(buscado)


def _dias(fecha: datetime, ahora: datetime) -> int:
    inicio = datetime.combine(fecha.astimezone(LIMA).date(), datetime.min.time(), LIMA)
    return max(0, (ahora - inicio).days)


def _ficha(fila: tuple, ahora: datetime) -> dict:
    codigo, nombre, distrito, direccion, _lat, _lon, valor, fecha = fila
    return {"codigo_grifo": codigo, "grifo": nombre, "distrito": distrito, "direccion": direccion,
            "precio_surtidor": round(valor, 2), "fecha_precio": fecha.astimezone(LIMA).date().isoformat(),
            "precio_antiguo": _dias(fecha, ahora) > config.DIAS_PRECIO_ANTIGUO}


def buscar_grifos(combustible: str, distrito: str, galones: float = 0,
                  rendimiento: float = 0, limite: int = 3) -> dict:
    """Grifos para cargar un combustible cerca de un distrito de Lima o Callao.

    Args:
        combustible: nombre o código (gasohol regular, gasohol premium, GLP, GNV, diésel B5...).
        distrito: distrito de Lima Metropolitana o Callao.
        galones: cantidad a cargar (m³ para GNV). Déjalo en 0 salvo que el usuario diga cuánto.
        rendimiento: km por galón (o por m³). Déjalo en 0 salvo que el usuario diga el de su vehículo.
        limite: cuántos grifos devolver (1 a 10).
    """
    producto = _combustible(combustible)
    if producto is None:
        return {"error": "Combustible no reconocido o ambiguo",
                "opciones": [p[1] for p in datos.productos()]}
    codigo, nombre, unidad = producto
    lugar = _distrito(distrito, datos.distritos())
    if lugar is None:
        return {"error": f"No hay datos del distrito '{distrito}' (solo Lima Metropolitana y Callao)"}
    cantidad_def, rendimiento_def, ralenti = precio.UNIDADES[unidad]
    cantidad = galones if galones > 0 else cantidad_def
    rinde = rendimiento if rendimiento > 0 else precio.RENDIMIENTO_PROPIO.get(codigo, rendimiento_def)
    limite = max(1, min(int(limite), 10))

    ahora, tramos, origen = _ahora(), _tramos(), (lugar[1], lugar[2])
    filas = datos.precios_de(codigo)
    cerca = []
    for fila in filas:
        recta = precio.haversine_km(origen, (fila[4], fila[5]))
        if recta <= precio.RADIO_KM:
            km = precio.km_por_calles(recta, tramos)
            costo = precio.costear(fila[6], km, cantidad, rinde, ralenti)
            cerca.append({**_ficha(fila, ahora), "km_por_calles": km, **costo})

    vigentes = [g for g in cerca if not g["precio_antiguo"]]
    referencia = min(vigentes or cerca, key=lambda g: g["km_por_calles"], default=None)
    cerca.sort(key=lambda g: (g["precio_antiguo"], g["precio_final"]))
    mejores = [{**g,
                "km_por_calles": round(g["km_por_calles"], 1),
                "precio_final": round(g["precio_final"], 2),
                "total": round(g["total"], 2),
                "minutos_ida_vuelta": round(g["minutos_ida_vuelta"]),
                "ahorro_frente_al_mas_cercano": round(referencia["total"] - g["total"], 2)}
               for g in cerca[:limite]]
    en_distrito = [_ficha(f, ahora) for f in filas if f[2] == lugar[0]]
    en_distrito.sort(key=lambda g: (g["precio_antiguo"], g["precio_surtidor"]))
    return {"combustible": nombre, "unidad": unidad, "distrito": lugar[0],
            "supuestos": {"cantidad": cantidad, "rendimiento_km": rinde, "radio_km": precio.RADIO_KM,
                          "origen": "centro del distrito"},
            "grifos_en_radio": len(cerca),
            "mejor_precio_final": mejores,
            "mas_baratos_en_el_distrito": en_distrito[:limite]}


def historial_precio(codigo_grifo: str, combustible: str) -> dict:
    """Últimos cambios de precio de un combustible en un grifo (código obtenido de buscar_grifos)."""
    producto = _combustible(combustible)
    if producto is None:
        return {"error": "Combustible no reconocido o ambiguo",
                "opciones": [p[1] for p in datos.productos()]}
    codigo, nombre, unidad = producto
    actual = next((f for f in datos.precios_de(codigo) if f[0] == str(codigo_grifo).strip()), None)
    if actual is None:
        return {"error": "Ese grifo no tiene precio registrado para ese combustible"}
    cambios = [{"desde": desde.astimezone(LIMA).date().isoformat(), "precio": valor,
                "precio_anterior": anterior,
                "cambio": None if cambio is None else round(cambio, 2)}
               for desde, valor, anterior, cambio in datos.cambios_de(actual[0], codigo)]
    return {"combustible": nombre, "unidad": unidad, **_ficha(actual, _ahora()),
            "cambios": cambios}


def estado_datos() -> dict:
    """¿Qué tan actualizados están los datos?"""
    revision, con_cambios, archivo = datos.corridas()
    ahora = _ahora()
    texto = lambda t: t.astimezone(LIMA).isoformat(timespec="minutes") if t else None
    return {"ultima_revision": texto(revision), "ultima_carga_con_cambios": texto(con_cambios),
            "fecha_archivo_osinergmin": texto(archivo),
            "horas_desde_ultima_revision":
                round((ahora - revision).total_seconds() / 3600, 1) if revision else None}
