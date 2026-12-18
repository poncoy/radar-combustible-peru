"""Convierte el resultado de una búsqueda en la tarjeta «ganador grande» del chat. Sin IA de por medio."""
import re
from urllib.parse import urlencode

from agente import datos, herramientas

_SOCIEDAD = re.compile(r"[\s,.-]+(S\.?\s?A\.?\s?C|E\.?\s?I\.?\s?R\.?\s?L|S\.?\s?R\.?\s?L|S\.?\s?A)\.?\s*$", re.I)
_GENERICO = re.compile(r"^(ESTACI[OÓ]N DE SERVICIOS?|SERVICENTRO)\s+", re.I)


def nombre_corto(razon_social: str) -> str:
    limpio = _SOCIEDAD.sub("", razon_social.strip())
    limpio = _GENERICO.sub("", limpio) or limpio
    return limpio.title()


def _lista(herramienta: str, r: dict, respuesta: str) -> tuple[str, list[dict], str] | None:
    if herramienta == "mas_baratos_lima":
        return "💰 El más barato de Lima", r.get("mas_baratos_en_lima_y_callao") or [], "precio_surtidor"
    if herramienta == "mas_caros":
        donde = "Lima" if r.get("donde") == "Lima y Callao" else str(r.get("donde", "")).title()
        return f"💸 El más caro de {donde}", r.get("mas_caros") or [], "precio_surtidor"
    if herramienta == "buscar_grifos":
        if "Te conviene" in respuesta:
            return "👍 El que más te conviene, ya con el viaje", r.get("mejor_precio_final") or [], "precio_final"
        if "más barato en" in respuesta:
            donde = str(r.get("distrito", "")).title()
            return f"💰 El más barato en {donde}", r.get("mas_baratos_en_el_distrito") or [], "precio_surtidor"
    return None


def _mapa(ficha: dict, puntos: dict) -> str:
    destino = puntos.get(ficha["codigo_grifo"]) or f"{ficha['direccion']}, {ficha['distrito']}, Lima, Perú"
    return "https://www.google.com/maps/dir/?" + urlencode({"api": 1, "destination": destino})


def _empatados(campo: str, primero: dict, resultado: dict, herramienta: str, filas: list[tuple]) -> list[dict]:
    """TODOS los grifos al mismo precio que el primero (no solo los 3 que vio la IA). Vacío si no hay empate."""
    if campo != "precio_surtidor":
        return []
    donde = {"mas_caros": resultado.get("donde"), "buscar_grifos": resultado.get("distrito")}.get(herramienta)
    ahora = herramientas._ahora()
    iguales = []
    for fila in filas:
        if donde and donde != "Lima y Callao" and fila[2] != donde:
            continue
        f = herramientas._ficha(fila, ahora)
        if f["precio_surtidor"] == primero["precio_surtidor"] and f["precio_antiguo"] == primero["precio_antiguo"]:
            iguales.append({"nombre": nombre_corto(f["grifo"]), "distrito": str(f["distrito"]).title(),
                            "direccion": " ".join(str(f["direccion"]).split()).title()[:70],
                            "lat": fila[4], "lon": fila[5], "mapa": _mapa(f, {f["codigo_grifo"]: f"{fila[4]},{fila[5]}"})})
    return iguales if len(iguales) > 1 else []


def _punto(f: dict) -> dict:
    return {"nombre": nombre_corto(f["grifo"]), "distrito": str(f["distrito"]).title(),
            "direccion": " ".join(str(f["direccion"]).split()).title()[:70],
            "mapa": _mapa(f, {f["codigo_grifo"]: f"{f['lat']},{f['lon']}"})}


def _estadistica(r: dict) -> dict:
    tipico = r.get("grifo_mas_parecido_al_promedio")
    return {"tipo": "estadistica", "aviso": r.get("aviso_marca"), "titulo": f"📊 Promedio en {r['donde']}", "actualizado": r.get("datos_actualizados"),
            "filas": [{"combustible": c["combustible"], "unidad": "por m³" if "cúbic" in c["unidad"].lower() else "por galón",
                       "promedio": f"{c['promedio']:.2f}", "minimo": c["minimo"], "maximo": c["maximo"],
                       "pos": round(100 * (c["promedio"] - c["minimo"]) / max(c["maximo"] - c["minimo"], 0.01)),
                       "grifos": c["grifos"]} for c in r["combustibles"]],
            "tipico": tipico and {**_punto(tipico), "precios": [{"combustible": p["combustible"], "precio": f"{p['precio_surtidor']:.2f}"}
                                                                for p in tipico["precios"]]}}


def _comparacion(r: dict) -> dict:
    return {"tipo": "comparar", "titulo": f"⚖️ {r['combustible']}: promedio por zona o marca", "actualizado": r.get("datos_actualizados"),
            "unidad": "por m³" if "cúbic" in r["unidad"].lower() else "por galón",
            "grupos": [{"nombre": g["grupo"].title(), "promedio": f"{g['promedio']:.2f}", "valor": g["promedio"],
                        "minimo": f"{g['minimo']:.2f}", "grifos": g["grifos"], "barato": _punto(g["mas_barato"])}
                       for g in r["grupos"]],
            "diferencia": f"{r['diferencia_de_promedios']:.2f}", "aviso": r.get("aviso_marca")}


def desde(r: dict) -> dict | None:
    """Tarjeta para la respuesta `r` del agente, o None si debe mostrarse como texto."""
    llamadas, resultados = r.get("herramientas") or [], r.get("resultados") or []
    if len(llamadas) != 1 or len(resultados) != 1 or "🕒" not in r.get("respuesta", ""):
        return None
    resultado = resultados[0]
    if not isinstance(resultado, dict) or "error" in resultado:
        return None
    if llamadas[0][0] == "estadisticas":
        return _estadistica(resultado)
    if llamadas[0][0] == "comparar_grupos":
        return _comparacion(resultado)
    elegido = _lista(llamadas[0][0], resultado, r["respuesta"])
    if not elegido or not elegido[1]:
        return None
    titulo, fichas, campo = elegido
    producto = herramientas._combustible(str(resultado.get("combustible", "")))
    filas = datos.precios_de(producto[0]) if producto else []
    puntos = {f[0]: f"{f[4]},{f[5]}" for f in filas}
    return {"empate": _empatados(campo, fichas[0], resultado, llamadas[0][0], filas),
            "titulo": titulo, "combustible": resultado.get("combustible"),
            "actualizado": resultado.get("datos_actualizados"),
            "grifos": [{"nombre": nombre_corto(f["grifo"]), "distrito": str(f["distrito"]).title(),
                        "precio": f"{f[campo]:.2f}", "antiguo": bool(f.get("precio_antiguo")),
                        "mapa": _mapa(f, puntos)} for f in fichas[:3]]}
