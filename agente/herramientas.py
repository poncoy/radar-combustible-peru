"""Las 3 herramientas del agente. Devuelven datos; el modelo solo los redacta."""
import json
import unicodedata
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from agente import datos, precio, rutas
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


DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _dia(momento: datetime) -> str:
    """'martes 15/12', en hora de Lima. Se calcula aquí: el modelo no debe deducir días de la semana."""
    t = momento.astimezone(LIMA)
    return f"{DIAS[t.weekday()]} {t:%d/%m}"


def _dia_y_hora(momento: datetime | None) -> str | None:
    """'martes 15/12 a las 6:23 PM'."""
    if momento is None:
        return None
    t = momento.astimezone(LIMA)
    return f"{_dia(t)} a las {t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'}"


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
            "precio_surtidor": round(valor, 2), "fecha_precio": fecha.astimezone(LIMA).date().isoformat(), "fecha_precio_texto": _dia(fecha),
            "precio_antiguo": _dias(fecha, ahora) > config.DIAS_PRECIO_ANTIGUO}


def _origen(lugar: str, distrito: tuple) -> tuple[tuple[float, float], dict]:
    """Punto de partida: el lugar que escribió la persona si se encuentra; si no, el centro del distrito."""
    centro = (distrito[1], distrito[2])
    if lugar.strip():
        punto = rutas.ubicar(lugar.strip(), distrito[0], centro)
        if punto:
            return punto, {"origen": lugar.strip()}
        return centro, {"origen": "centro del distrito", "lugar_no_encontrado": lugar.strip()}
    return centro, {"origen": "centro del distrito"}


def _costear_ruta(valor: float, medida: tuple[float, float], hora: int,
                  cantidad: float, rinde: float, ralenti: float) -> dict:
    """Costo con km y tiempo de ruta real, ajustado por el tráfico de esa hora."""
    km, minutos_libre = medida
    minutos = rutas.minutos_con_trafico(max(minutos_libre, 0.5), hora)
    costo = precio.costear(valor, km, cantidad, rinde, ralenti, kmh=max(km, 0.05) / (minutos / 60))
    return {**costo, "km_por_calles": km, "minutos_ida_vuelta_sin_trafico": round(2 * minutos_libre)}


def buscar_grifos(combustible: str, distrito: str, galones: float = 0, rendimiento: float = 0,
                  limite: int = 3, lugar: str = "", hora: int = -1) -> dict:
    """Grifos para cargar un combustible cerca de un distrito de Lima o Callao.

    Args:
        combustible: nombre o código (gasohol regular, gasohol premium, GLP, GNV, diésel B5...).
        distrito: distrito de Lima Metropolitana o Callao.
        galones: cantidad a cargar (m³ para GNV). Déjalo en 0 salvo que el usuario diga cuánto.
        rendimiento: km por galón (o por m³). Déjalo en 0 salvo que el usuario diga el de su vehículo.
        limite: cuántos grifos devolver (1 a 10).
        lugar: calle, cruce o sitio donde está la persona, si lo dijo (ej. "La Cruceta"). Si no, vacío.
        hora: hora del día de 0 a 23, solo si la persona la dijo (7 pm = 19). Si no, -1.
    """
    lugar_dicho = lugar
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

    ahora, tramos = _ahora(), _tramos()
    origen, ubicacion = _origen(lugar_dicho, lugar)
    hora = hora if 0 <= hora <= 23 else ahora.astimezone(LIMA).hour
    filas = datos.precios_de(codigo)
    en_radio = [f for f in filas if precio.haversine_km(origen, (f[4], f[5])) <= precio.RADIO_KM]
    # Ruta real solo si hay un punto exacto de partida; desde el centro se calcula igual que la web.
    exacto = ubicacion["origen"] != "centro del distrito"
    medidas = rutas.medir(origen, [(f[4], f[5]) for f in en_radio]) if exacto else None
    cerca = []
    for i, fila in enumerate(en_radio):
        if medidas:
            costo = _costear_ruta(fila[6], medidas[i], hora, cantidad, rinde, ralenti)
        else:
            km = precio.km_por_calles(precio.haversine_km(origen, (fila[4], fila[5])), tramos)
            costo = {"km_por_calles": km, **precio.costear(fila[6], km, cantidad, rinde, ralenti)}
        cerca.append({**_ficha(fila, ahora), **costo})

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
            "datos_actualizados": _dia_y_hora(datos.corridas()[0]),
            "supuestos": {"cantidad": cantidad, "rendimiento_km": rinde, "radio_km": precio.RADIO_KM,
                          **ubicacion},
            "grifos_en_radio": len(cerca),
            "mejor_precio_final": mejores,
            "mas_baratos_en_el_distrito": en_distrito[:limite]}


def mas_baratos_lima(combustible: str, limite: int = 3) -> dict:
    """Los grifos con el precio de surtidor más bajo en toda Lima Metropolitana y Callao, sin filtrar por distrito.

    Args:
        combustible: nombre o código (gasohol regular, gasohol premium, GLP, GNV, diésel B5...).
        limite: cuántos grifos devolver (1 a 10).
    """
    producto = _combustible(combustible)
    if producto is None:
        return {"error": "Combustible no reconocido o ambiguo",
                "opciones": [p[1] for p in datos.productos()]}
    codigo, nombre, unidad = producto
    ahora = _ahora()
    fichas = [_ficha(f, ahora) for f in datos.precios_de(codigo)]
    fichas.sort(key=lambda g: (g["precio_antiguo"], g["precio_surtidor"]))
    return {"combustible": nombre, "unidad": unidad,
            "datos_actualizados": _dia_y_hora(datos.corridas()[0]),
            "mas_baratos_en_lima_y_callao": fichas[:max(1, min(int(limite), 10))]}


def comparar_viaje(combustible: str, distrito_actual: str, distrito_destino: str, galones: float = 0,
                   rendimiento: float = 0, peaje: float = 0, lugar_actual: str = "", hora: int = -1) -> dict:
    """¿Conviene cargar donde estoy o ir a otro distrito? Cuenta el viaje y, si lo hay, el peaje.

    Args:
        combustible: nombre o código (gasohol regular, gasohol premium, GLP, GNV...).
        distrito_actual: distrito donde está la persona ahora.
        distrito_destino: el otro distrito que está considerando.
        galones: cantidad a cargar (m³ para GNV). Déjalo en 0 salvo que el usuario diga cuánto.
        rendimiento: km por galón (o por m³). Déjalo en 0 salvo que el usuario diga el de su vehículo.
        peaje: soles en peajes de todo el viaje. Déjalo en 0 salvo que el usuario diga cuánto cuesta.
        lugar_actual: calle, cruce o sitio donde está la persona, si lo dijo (ej. "La Cruceta"). Si no, vacío.
        hora: hora del día de 0 a 23, solo si la persona la dijo (7 pm = 19). Si no, -1.
    """
    aqui = buscar_grifos(combustible, distrito_actual, galones, rendimiento, limite=1,
                         lugar=lugar_actual, hora=hora)
    if "error" in aqui:
        return aqui
    alla = buscar_grifos(combustible, distrito_destino, galones, rendimiento, limite=1)
    if "error" in alla:
        return alla
    if aqui["distrito"] == alla["distrito"]:
        return {"error": "Los dos lugares son el mismo distrito; usa buscar_grifos"}
    for lado in (aqui, alla):
        if not lado["mejor_precio_final"]:
            return {"error": f"No hay grifos con {lado['combustible']} a menos de {precio.RADIO_KM:g} km "
                             f"del centro de {lado['distrito']}"}

    codigo, _nombre, unidad = _combustible(combustible)
    cantidad, rinde = aqui["supuestos"]["cantidad"], aqui["supuestos"]["rendimiento_km"]
    ralenti = precio.UNIDADES[unidad][2]
    centros = {d[0]: (d[1], d[2]) for d in datos.distritos()}
    origen, destino, ahora, tramos = centros[aqui["distrito"]], centros[alla["distrito"]], _ahora(), _tramos()

    # Ir solo a cargar: cada grifo del destino, costeado desde donde está la persona (ida y vuelta).
    if aqui["supuestos"]["origen"] != "centro del distrito":
        origen = rutas.ubicar(lugar_actual.strip(), aqui["distrito"], origen) or origen
    hora = hora if 0 <= hora <= 23 else ahora.astimezone(LIMA).hour
    alla_cerca = [f for f in datos.precios_de(codigo)
                  if precio.haversine_km(destino, (f[4], f[5])) <= precio.RADIO_KM]
    alla_cerca = sorted(alla_cerca, key=lambda f: f[6])[:rutas.MAX_DESTINOS]
    medidas = rutas.medir(origen, [(f[4], f[5]) for f in alla_cerca])
    viajes = []
    for i, fila in enumerate(alla_cerca):
        if medidas:
            c = _costear_ruta(fila[6], medidas[i], hora, cantidad, rinde, ralenti)
        else:
            km_aprox = precio.km_por_calles(precio.haversine_km(origen, (fila[4], fila[5])), tramos)
            c = {"km_por_calles": km_aprox, **precio.costear(fila[6], km_aprox, cantidad, rinde, ralenti)}
        ficha = _ficha(fila, ahora)
        viajes.append((ficha["precio_antiguo"], c, ficha))
    _, costo, ficha = min(viajes, key=lambda v: (v[0], v[1]["total"]))
    km = costo["km_por_calles"]

    peaje = max(0.0, float(peaje))
    local, cerca_alla = aqui["mejor_precio_final"][0], alla["mejor_precio_final"][0]
    total_ir = costo["total"] + peaje
    diferencia = round(local["total"] - total_ir, 2)
    de_paso = round(local["total"] - cerca_alla["total"] - peaje, 2)
    resumen = lambda g: {k: g[k] for k in ("grifo", "direccion", "distrito", "precio_surtidor", "fecha_precio",
                                           "fecha_precio_texto", "precio_antiguo")}
    return {
        "combustible": aqui["combustible"], "unidad": unidad,
        "supuestos": aqui["supuestos"], "peaje_contado": round(peaje, 2),
        "quedarse": {**resumen(local), "distrito_buscado": aqui["distrito"], "total": local["total"]},
        "ir_solo_a_cargar": {
            **resumen(ficha), "distrito_buscado": alla["distrito"],
            "km_de_ida": round(km, 1), "minutos_ida_vuelta": round(costo["minutos_ida_vuelta"]),
            "minutos_ida_vuelta_sin_trafico": costo.get("minutos_ida_vuelta_sin_trafico"),
            "tiempo_medido_con_ruta_real": medidas is not None,
            "combustible_en_el_surtidor": round(ficha["precio_surtidor"] * cantidad, 2),
            "costo_del_viaje_sin_peaje": round(costo["total"] - ficha["precio_surtidor"] * cantidad, 2),
            "total": round(total_ir, 2),
            "conviene": diferencia > 0,
            "ahorras" if diferencia > 0 else "pierdes": abs(diferencia),
            "peaje_maximo_para_que_convenga": round(max(0.0, local["total"] - costo["total"]), 2)},
        "si_igual_vas_para_alla": {
            **resumen(cerca_alla), "total": round(cerca_alla["total"] + peaje, 2),
            "conviene": de_paso > 0, "ahorras" if de_paso > 0 else "pierdes": abs(de_paso)},
        "datos_actualizados": aqui["datos_actualizados"],
    }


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
    cambios = [{"desde": desde.astimezone(LIMA).date().isoformat(), "desde_texto": _dia(desde), "precio": valor,
                "precio_anterior": anterior,
                "cambio": None if cambio is None else round(cambio, 2)}
               for desde, valor, anterior, cambio in datos.cambios_de(actual[0], codigo)]
    ficha = _ficha(actual, _ahora())
    # Sin fecha_precio: es cuándo el grifo volvió a reportar, y se confundía con la fecha del cambio.
    del ficha["fecha_precio"], ficha["fecha_precio_texto"]
    ultimo = next((c for c in cambios if c["cambio"]), None)
    return {"combustible": nombre, "unidad": unidad, **ficha,
            "fecha_del_ultimo_cambio": ultimo["desde_texto"] if ultimo else None,
            "datos_actualizados": _dia_y_hora(datos.corridas()[0]),
            "cambios": cambios}


def estado_datos() -> dict:
    """¿Qué tan actualizados están los datos?"""
    revision, con_cambios, archivo = datos.corridas()
    ahora = _ahora()
    texto = lambda t: t.astimezone(LIMA).isoformat(timespec="minutes") if t else None
    return {"datos_actualizados": _dia_y_hora(revision), "ultima_revision": texto(revision), "ultima_carga_con_cambios": texto(con_cambios),
            "fecha_archivo_osinergmin": texto(archivo),
            "horas_desde_ultima_revision":
                round((ahora - revision).total_seconds() / 3600, 1) if revision else None}
