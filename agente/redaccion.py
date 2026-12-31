"""Redacta sin IA las respuestas más comunes, con los mismos moldes de agent.py.

Solo cuando se entienden TODAS las palabras de la pregunta. Si hay algo más (peaje, pasajeros, dinero...),
devuelve None y la redacta el modelo, como siempre.
"""
import re

from agente import guardas
from agente.herramientas import ALIAS_DISTRITO, _plano

_CONVIENE = set("conviene convenga convendria conveniente gastar gastando gasto menos".split())
_BARATO = set("barato barata baratos baratas economico economica economicos".split())
_CARO = set("caro cara caros caras".split())
_COMUNES = set("""a al cerca con cual cuales cuanto cargar cargo carga comprar compro de del dime donde echar echo el en
    es esta estan estoy favor grifo grifos hola ir juan la las llenar lleno los me mas necesito para por precio puedo que
    quiero salgo saber si son tanque toda todo un una vende venden voy y yo lima
    glp gnv gas natural licuado gasolina gasohol diesel petroleo premium regular b5 db5 90 95 97""".split())
_NUMEROS = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:galones|galon|gal|km por galon)\b"
                      r"|\b(?:a las?\s+)?\d{1,2}(?::00)?\s*(?:[ap]\.?\s?m\b\.?|de la (?:manana|tarde|noche)\b)", re.I)


def _intencion(texto: str, permitidas: set[str]) -> str | None:
    """'conviene', 'barato' o 'caro'; None si la pregunta trae algo que no entra en un molde."""
    plano = _NUMEROS.sub(" ", _plano(texto).lower())
    if re.search(r"\bmas\b(?!\s+(barat|economic|car[oa]|conven))", plano):      # «el más cerca» es otra pregunta
        return None
    palabras = guardas._palabras(plano)
    if palabras - _COMUNES - _CONVIENE - _BARATO - _CARO - permitidas:
        return None
    dichas = [n for n, grupo in (("conviene", _CONVIENE), ("barato", _BARATO), ("caro", _CARO)) if palabras & grupo]
    return dichas[0] if len(dichas) == 1 else None if dichas else "conviene"


def _unidad(r: dict) -> tuple[str, str]:
    return ("m³", "m³") if "cúbic" in r["unidad"].lower() else ("galón", "galones")


def _conviene(r: dict) -> str:
    g, s, (uno, varios) = r["mejor_precio_final"][0], r["supuestos"], _unidad(r)
    if g["minutos_ida_vuelta"] is not None:
        tiempo = f"⏱️ Unos {g['minutos_ida_vuelta']} min entre ir y volver, con el tráfico {s['trafico']}"
    elif g.get("tiempo_supuesto"):
        tiempo = "⏱️ Sin datos de tráfico de este grifo: conté una demora parecida a la de los otros"
    else:
        tiempo = "⏱️ Sin datos de tráfico: no conté el tiempo del viaje"
    desde = f"el centro de {r['distrito'].title()}" if s["origen"] == "centro del distrito" else s["origen"]
    lineas = [f"⛽ Te conviene **{g['grifo']}**",
              f"📍 {g['direccion']}, {g['distrito']}",
              f"💰 **S/ {g['precio_final']:.2f}** por {uno}, ya con el viaje de ida y vuelta",
              tiempo,
              f"🏷️ En el surtidor: S/ {g['precio_surtidor']:.2f} (precio del {g['fecha_precio_texto']})",
              f"💡 Calculado para {s['cantidad']:g} {varios} y {s['rendimiento_km']:g} km por {uno}, "
              f"desde {desde} (hasta {s['radio_km']:g} km)"]
    if "lugar_no_encontrado" in s:
        lineas.append(f"📌 No encontré \"{s['lugar_no_encontrado']}\" en el mapa, así que calculé desde {desde}.")
    if "tiempo_estimado" in s:
        lineas.append("⚠️ No pude medir la ruta real: la distancia es aproximada.")
    return "\n".join(lineas)


def _barato_en_distrito(r: dict) -> str:
    g, *otros = r["mas_baratos_en_el_distrito"]
    iguales = [o["grifo"] for o in otros if o["precio_surtidor"] == g["precio_surtidor"]]
    return "\n".join([f"⛽ El más barato en {r['distrito'].title()}: **{g['grifo']}**", f"📍 {g['direccion']}",
                      f"💰 **S/ {g['precio_surtidor']:.2f}** por {_unidad(r)[0]} (precio del {g['fecha_precio_texto']})",
                      *([f"🤝 Al mismo precio: {', '.join(iguales)}"] if iguales else [])])


def _podio(titulo: str, fichas: list[dict], uno: str) -> str:
    g, *otros = fichas[:3]
    return "\n".join([titulo, f"🥇 **{g['grifo']}**, {g['distrito']}: **S/ {g['precio_surtidor']:.2f}** por {uno} "
                              f"({g['fecha_precio_texto']})", f"📍 {g['direccion']}",
                      *(f"{m} {o['grifo']}, {o['distrito']}: S/ {o['precio_surtidor']:.2f}" for m, o in zip("🥈🥉", otros))])


# (herramienta, intención) -> (campo con los grifos, cómo se escribe)
_MOLDES = {
    ("buscar_grifos", "conviene"): ("mejor_precio_final", _conviene),
    ("buscar_grifos", "barato"): ("mas_baratos_en_el_distrito", _barato_en_distrito),
    ("mas_baratos_lima", "barato"): ("mas_baratos_en_lima_y_callao", lambda r: _podio(
        "⛽ Los más baratos en Lima y Callao:", r["mas_baratos_en_lima_y_callao"], _unidad(r)[0])),
    ("mas_caros", "caro"): ("mas_caros", lambda r: _podio(
        f"💸 Los más caros en {r['donde']}:", r["mas_caros"], _unidad(r)[0])),
}


def redactar(texto: str, herramienta: str, r: dict) -> str | None:
    """La respuesta ya escrita, o None si debe escribirla el modelo."""
    if not isinstance(r, dict) or "error" in r:
        return None
    zona = _plano(r.get("distrito") or r.get("donde") or "Lima y Callao")
    alias = " ".join(a for a, d in ALIAS_DISTRITO.items() if d == zona)
    lugar = r.get("supuestos", {}).get("origen", "") + " " + r.get("supuestos", {}).get("lugar_no_encontrado", "")
    campo, molde = _MOLDES.get((herramienta, _intencion(texto, guardas._palabras(f"{zona} {alias} {lugar}"))), (None, None))
    if not campo or not r.get(campo) or any(g["precio_antiguo"] for g in r[campo][:3]):
        return None
    return f"{molde(r)}\n🕒 Actualizado: {r['datos_actualizados']}"
