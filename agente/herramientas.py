"""Las 3 herramientas del agente. Devuelven datos; el modelo solo los redacta."""
import json
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import mean, median
from zoneinfo import ZoneInfo

from agente import datos, precio, rutas
from src import config

LIMA = ZoneInfo(config.ZONA_HORARIA)
A_LA_VEZ = 4                  # TomTom gratis admite 5 consultas por segundo
CONSULTAS_EXTRA = 5           # tope de consultas a TomTom por pregunta, además de los grifos que se muestran
_FACTOR = Path(__file__).parent.parent / "analisis" / "factor_rodeo.json"
ALIAS_COMBUSTIBLE = {"glp": "49", "gnv": "131", "124": "126", "125": "127"}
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
    nombre = lambda t: _plano(t).replace("GASOHOL", "GASOLINA")     # son el mismo producto
    buscado = nombre(texto)
    codigo = ALIAS_COMBUSTIBLE.get(texto.strip().lower(), texto.strip())
    exactos = [p for p in catalogo if p[0] == codigo or nombre(p[1]) == buscado]
    if exactos:
        return exactos[0]
    parecidos = [p for p in catalogo if buscado and buscado in nombre(p[1])]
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


def _salida(hora: int, ahora: datetime) -> datetime | None:
    """La próxima vez que sea esa hora en Lima. None = ahora (no dijo hora, o es la hora actual)."""
    ahora = ahora.astimezone(LIMA)
    if not 0 <= hora <= 23 or hora == ahora.hour:
        return None
    salida = ahora.replace(hour=hora, minute=0, second=0, microsecond=0)
    return salida if salida > ahora else salida + timedelta(days=1)


def _costear_ruta(valor: float, km: float, minutos_vivos: float | None,
                  cantidad: float, rinde: float, ralenti: float) -> dict:
    """Costo con km por calles. Con minutos de TomTom (tráfico de ahora) cobra el tiempo;
    sin minutos no cobra tiempo, igual que la web. Los minutos quedan en None si no hay dato."""
    if minutos_vivos is None:
        costo = precio.costear(valor, km, cantidad, rinde, ralenti, kmh=precio.KMH_PROMEDIO, valor_hora=0)
        return {**costo, "km_por_calles": km, "minutos_ida_vuelta": None}
    costo = precio.costear(valor, km, cantidad, rinde, ralenti, kmh=max(km, 0.05) / (max(minutos_vivos, 0.5) / 60))
    return {**costo, "km_por_calles": km}


def _ordenar_con_trafico(origen: tuple[float, float], grupo: list[dict], mostrar: int, cantidad: float,
                         rinde: float, ralenti: float, salida: datetime | None, referencia: dict | None = None) -> None:
    """Ordena el grupo por costo con la misma regla que la web: mide con TomTom a los primeros (a la vez), a los demás
    les supone la misma demora y, si uno sin medir sube a los que se muestran, lo mide y vuelve a ordenar.
    Las claves que empiezan con «_» no salen en la respuesta."""
    orden = lambda g: (g["precio_antiguo"], g["total"])
    grupo.sort(key=orden)
    consultas = 0
    while True:
        primeros = grupo[:mostrar] + ([referencia] if referencia else [])
        faltan = list({id(g): g for g in primeros if "_vivo" not in g}.values())
        faltan = faltan[:min(A_LA_VEZ, mostrar + CONSULTAS_EXTRA - consultas)]
        if not faltan:
            break
        with ThreadPoolExecutor(len(faltan)) as hilos:
            medidos = list(hilos.map(lambda g: rutas.minutos_en_vivo(origen, g["_punto"], salida), faltan))
        for g, minutos in zip(faltan, medidos):
            if minutos is not None:
                g["_vivo"], consultas = minutos, consultas + 1
        if not consultas:         # TomTom no responde: no se cobra tiempo a ninguno
            break
        demora = median(m["_vivo"] / max(m["_libre"], 0.1) for m in grupo if "_vivo" in m)
        for m in grupo:
            m.update(_costear_ruta(m["_valor"], m["km_por_calles"], m.get("_vivo", demora * m["_libre"]),
                                   cantidad, rinde, ralenti))
        grupo.sort(key=orden)
        if None in medidos:       # alguna falló: no insistir en esta pregunta
            break
    for m in grupo:
        if consultas and "_vivo" not in m:     # su demora es supuesta: nunca se muestra como medida
            m.update(minutos_ida_vuelta=None, tiempo_supuesto=True)


def _con_tiempo(g: dict) -> bool:
    return g["minutos_ida_vuelta"] is not None or "tiempo_supuesto" in g


def _sin_internas(g: dict) -> dict:
    return {k: v for k, v in g.items() if not k.startswith("_")}


def buscar_grifos(combustible: str, distrito: str, galones: float = 0, rendimiento: float = 0,
                  limite: int = 3, lugar: str = "", hora: int = -1) -> dict:
    """Grifos para cargar un combustible cerca de un distrito de Lima o Callao.

    Args:
        combustible: nombre o código (gasolina regular, gasolina premium, GLP, GNV, diésel B5...).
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
    salida = _salida(hora, ahora)
    filas = datos.precios_de(codigo)
    en_radio = [f for f in filas if precio.haversine_km(origen, (f[4], f[5])) <= precio.RADIO_KM]
    medidas = rutas.medir(origen, [(f[4], f[5]) for f in en_radio])
    cerca = []
    for i, fila in enumerate(en_radio):
        km = medidas[i][0] if medidas else precio.km_por_calles(precio.haversine_km(origen, (fila[4], fila[5])), tramos)
        costo = _costear_ruta(fila[6], km, None, cantidad, rinde, ralenti)
        cerca.append({**_ficha(fila, ahora), **costo, "_valor": fila[6], "_punto": (fila[4], fila[5]),
                      "_libre": medidas[i][1] if medidas else km})

    vigentes = [g for g in cerca if not g["precio_antiguo"]]
    referencia = min(vigentes or cerca, key=lambda g: g["km_por_calles"], default=None)
    _ordenar_con_trafico(origen, cerca, limite, cantidad, rinde, ralenti, salida, referencia)
    mejores = [{**_sin_internas(g),
                "km_por_calles": round(g["km_por_calles"], 1),
                "precio_final": round(g["precio_final"], 2),
                "total": round(g["total"], 2),
                "minutos_ida_vuelta": None if g["minutos_ida_vuelta"] is None else round(g["minutos_ida_vuelta"]),
                "ahorro_frente_al_mas_cercano": round(referencia["total"] - g["total"], 2)}
               for g in cerca[:limite]]
    en_distrito = [_ficha(f, ahora) for f in filas if f[2] == lugar[0]]
    en_distrito.sort(key=lambda g: (g["precio_antiguo"], g["precio_surtidor"]))
    return {"combustible": nombre, "unidad": unidad, "distrito": lugar[0],
            "datos_actualizados": _dia_y_hora(datos.corridas()[0]),
            "supuestos": {"cantidad": cantidad, "rendimiento_km": rinde, "radio_km": precio.RADIO_KM,
                          **ubicacion,
                          "trafico": f"previsto para el {_dia_y_hora(salida)}" if salida else "de ahora",
                          **({} if medidas or not en_radio else {"tiempo_estimado": "no se pudo medir la ruta real"})},
            "grifos_en_radio": len(cerca),
            "mejor_precio_final": mejores,
            "mas_baratos_en_el_distrito": en_distrito[:limite]}


def mas_baratos_lima(combustible: str, limite: int = 3) -> dict:
    """Los grifos con el precio de surtidor más bajo en toda Lima Metropolitana y Callao, sin filtrar por distrito.

    Args:
        combustible: nombre o código (gasolina regular, gasolina premium, GLP, GNV, diésel B5...).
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


def mas_caros(combustible: str, distrito: str = "", limite: int = 3) -> dict:
    """Los grifos con el precio de surtidor más ALTO, en un distrito o en toda Lima Metropolitana y Callao.

    Args:
        combustible: nombre o código (gasolina regular, gasolina premium, GLP, GNV, diésel B5...).
        distrito: distrito donde buscar. Vacío = toda Lima y Callao.
        limite: cuántos grifos devolver (1 a 10).
    """
    producto = _combustible(combustible)
    if producto is None:
        return {"error": "Combustible no reconocido o ambiguo",
                "opciones": [p[1] for p in datos.productos()]}
    codigo, nombre, unidad = producto
    filas = datos.precios_de(codigo)
    donde = "Lima y Callao"
    if distrito.strip():
        lugar = _distrito(distrito, datos.distritos())
        if lugar is None:
            return {"error": f"No hay datos del distrito '{distrito}' (solo Lima Metropolitana y Callao)"}
        donde = lugar[0]
        filas = [f for f in filas if f[2] == donde]
    ahora = _ahora()
    fichas = [_ficha(f, ahora) for f in filas]
    fichas.sort(key=lambda g: (g["precio_antiguo"], -g["precio_surtidor"]))
    return {"combustible": nombre, "unidad": unidad, "donde": donde,
            "datos_actualizados": _dia_y_hora(datos.corridas()[0]),
            "mas_caros": fichas[:max(1, min(int(limite), 10))]}


def zonas_por_precio(combustible: str, orden: str = "caras", limite: int = 3) -> dict:
    """Qué distritos de Lima y Callao están más caros o más baratos, según su precio típico (mediana).

    Args:
        combustible: nombre o código (gasolina regular, gasolina premium, GLP, GNV, diésel B5...).
        orden: "caras" o "baratas".
        limite: cuántos distritos devolver (1 a 10).
    """
    producto = _combustible(combustible)
    if producto is None:
        return {"error": "Combustible no reconocido o ambiguo",
                "opciones": [p[1] for p in datos.productos()]}
    codigo, nombre, unidad = producto
    ahora = _ahora()
    por_distrito: dict[str, list[float]] = {}
    for fila in datos.precios_de(codigo):
        ficha = _ficha(fila, ahora)
        if not ficha["precio_antiguo"]:
            por_distrito.setdefault(ficha["distrito"], []).append(ficha["precio_surtidor"])
    zonas = [{"distrito": d, "precio_tipico": round(median(v), 2), "grifos": len(v)}
             for d, v in por_distrito.items() if len(v) >= 3]
    zonas.sort(key=lambda z: z["precio_tipico"], reverse=orden.lower().startswith("car"))
    return {"combustible": nombre, "unidad": unidad, "orden": orden,
            "criterio": "mediana del precio de surtidor, distritos con 3 grifos o más",
            "datos_actualizados": _dia_y_hora(datos.corridas()[0]),
            "zonas": zonas[:max(1, min(int(limite), 10))]}


def _vigentes(codigo: str, ahora: datetime, distrito: str = "", marca: str = "") -> list[dict]:
    """Fichas con precio vigente (no antiguo), filtradas por distrito o marca. Con lat/lon para el mapa."""
    clave = _plano(marca)
    fichas = []
    for fila in datos.precios_de(codigo):
        f = _ficha(fila, ahora)
        if f["precio_antiguo"] or (distrito and f["distrito"] != distrito):
            continue
        if clave and clave not in _plano(f["grifo"]):
            continue
        fichas.append({**f, "lat": fila[4], "lon": fila[5]})
    return fichas


def _resumen(precios: list[float]) -> dict:
    return {"promedio": round(mean(precios), 2), "mediana": round(median(precios), 2),
            "minimo": round(min(precios), 2), "maximo": round(max(precios), 2), "grifos": len(precios)}


def estadisticas(combustibles: str, distrito: str = "", marca: str = "") -> dict:
    """Promedio, mediana, mínimo, máximo y cantidad de grifos de uno o varios combustibles, y el grifo
    que cobra más parecido al promedio. Sirve para "¿cuánto cuesta en promedio?", "¿cuántos grifos
    venden GNV?", "¿cuál es el rango de precios?". Solo cuenta precios vigentes.

    Args:
        combustibles: uno o hasta 3 combustibles separados por coma (ej. "GLP, gasolina regular").
        distrito: limitar a un distrito. Vacío = toda Lima y Callao.
        marca: limitar a una marca o razón social (ej. "Repsol", "Primax"). Vacío = todas.
    """
    pedidos = [t.strip() for t in combustibles.split(",") if t.strip()][:3]
    productos = [_combustible(t) for t in pedidos]
    if not productos or None in productos:
        return {"error": "Combustible no reconocido o ambiguo", "opciones": [p[1] for p in datos.productos()]}
    donde = "Lima y Callao"
    if distrito.strip():
        lugar = _distrito(distrito, datos.distritos())
        if lugar is None:
            return {"error": f"No hay datos del distrito '{distrito}' (solo Lima Metropolitana y Callao)"}
        donde = distrito_nombre = lugar[0]
    else:
        distrito_nombre = ""
    ahora = _ahora()
    por_combustible, filas = {}, []
    for codigo, nombre, unidad in productos:
        fichas = _vigentes(codigo, ahora, distrito_nombre, marca)
        if not fichas:
            return {"error": f"No hay grifos con {nombre} y precio vigente" + (f" de la marca {marca}" if marca else "")
                             + f" en {donde}"}
        por_combustible[codigo] = {f["codigo_grifo"]: f for f in fichas}
        filas.append({"combustible": nombre, "unidad": unidad,
                      **_resumen([f["precio_surtidor"] for f in fichas])})
    promedios = {c: next(r for r in filas if r["combustible"] == n)["promedio"]
                 for c, n, _u in productos}
    comunes = set.intersection(*(set(d) for d in por_combustible.values()))
    tipico = None
    if comunes:
        def desvio(k):
            return sum(abs(por_combustible[c][k]["precio_surtidor"] / promedios[c] - 1) for c in por_combustible)
        k = min(sorted(comunes), key=desvio)
        base = next(iter(por_combustible.values()))[k]
        tipico = {"grifo": base["grifo"], "distrito": base["distrito"], "direccion": base["direccion"],
                  "lat": base["lat"], "lon": base["lon"], "codigo_grifo": k,
                  "precios": [{"combustible": n, "precio_surtidor": por_combustible[c][k]["precio_surtidor"]}
                              for c, n, _u in productos]}
    return {"donde": donde + (f", marca {marca}" if marca else ""), "criterio": "solo precios vigentes",
            **({"aviso_marca": "Osinergmin no informa la marca comercial: solo cuenta los grifos cuya razón social lleva ese nombre, que pueden ser pocos."} if marca else {}),
            "datos_actualizados": _dia_y_hora(datos.corridas()[0]),
            "combustibles": filas, "grifos_que_venden_todos": len(comunes),
            "grifo_mas_parecido_al_promedio": tipico}


def comparar_grupos(combustible: str, grupos: str) -> dict:
    """Compara el precio de un combustible entre 2 a 4 distritos y/o marcas (ej. "Repsol, Primax" o
    "Surco, Miraflores, San Isidro"). Para "¿dónde es más barato, X o Y?", "¿qué marca cobra menos?".

    Args:
        combustible: nombre o código (gasolina regular, gasolina premium, GLP, GNV, diésel B5...).
        grupos: 2 a 4 distritos o marcas separados por coma.
    """
    producto = _combustible(combustible)
    if producto is None:
        return {"error": "Combustible no reconocido o ambiguo", "opciones": [p[1] for p in datos.productos()]}
    codigo, nombre, unidad = producto
    pedidos = [g.strip() for g in grupos.split(",") if g.strip()][:4]
    if len(pedidos) < 2:
        return {"error": "Dame al menos dos distritos o marcas para comparar"}
    ahora, lista, resultado = _ahora(), datos.distritos(), []
    for pedido in pedidos:
        lugar = _distrito(pedido, lista)
        fichas = _vigentes(codigo, ahora, distrito=lugar[0] if lugar else "", marca="" if lugar else pedido)
        if not fichas:
            return {"error": f"No encontré grifos con {nombre} y precio vigente para '{pedido}'"}
        barato = min(fichas, key=lambda f: f["precio_surtidor"])
        resultado.append({"grupo": lugar[0] if lugar else pedido.strip().title(), "tipo": "distrito" if lugar else "marca",
                          **_resumen([f["precio_surtidor"] for f in fichas]),
                          "mas_barato": {k: barato[k] for k in ("codigo_grifo", "grifo", "distrito", "direccion",
                                                               "precio_surtidor", "lat", "lon")}})
    resultado.sort(key=lambda g: g["promedio"])
    return {"combustible": nombre, "unidad": unidad, "criterio": "promedio de precios vigentes",
            "datos_actualizados": _dia_y_hora(datos.corridas()[0]),
            **({"aviso_marca": "Osinergmin no informa la marca comercial: solo cuenta los grifos cuya razón social lleva ese nombre, que pueden ser pocos."} if any(g["tipo"] == "marca" for g in resultado) else {}),
            "grupos": resultado,
            "diferencia_de_promedios": round(resultado[-1]["promedio"] - resultado[0]["promedio"], 2)}


def comparar_viaje(combustible: str, distrito_actual: str, distrito_destino: str, galones: float = 0,
                   rendimiento: float = 0, peaje: float = 0, lugar_actual: str = "", hora: int = -1) -> dict:
    """¿Conviene cargar donde estoy o ir a otro distrito? Cuenta el viaje y, si lo hay, el peaje.

    Args:
        combustible: nombre o código (gasolina regular, gasolina premium, GLP, GNV...).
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
    alla = buscar_grifos(combustible, distrito_destino, galones, rendimiento, limite=1, hora=hora)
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
    salida = _salida(hora, ahora)
    alla_cerca = [f for f in datos.precios_de(codigo)
                  if precio.haversine_km(destino, (f[4], f[5])) <= precio.RADIO_KM]
    alla_cerca = sorted(alla_cerca, key=lambda f: f[6])[:rutas.MAX_DESTINOS]
    medidas = rutas.medir(origen, [(f[4], f[5]) for f in alla_cerca])
    viajes = []
    for i, fila in enumerate(alla_cerca):
        km = medidas[i][0] if medidas else precio.km_por_calles(precio.haversine_km(origen, (fila[4], fila[5])), tramos)
        c = _costear_ruta(fila[6], km, None, cantidad, rinde, ralenti)
        ficha = _ficha(fila, ahora)
        viajes.append({**c, "precio_antiguo": ficha["precio_antiguo"], "_ficha": ficha, "_valor": fila[6],
                       "_punto": (fila[4], fila[5]), "_libre": medidas[i][1] if medidas else km})
    _ordenar_con_trafico(origen, viajes, 1, cantidad, rinde, ralenti, salida)
    costo, ficha = viajes[0], viajes[0]["_ficha"]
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
        **({"trafico_solo_en_un_lado": True} if len({_con_tiempo(g) for g in (local, cerca_alla, costo)}) > 1 else {}),
        "quedarse": {**resumen(local), "distrito_buscado": aqui["distrito"], "total": local["total"]},
        "ir_solo_a_cargar": {
            **resumen(ficha), "distrito_buscado": alla["distrito"],
            "km_de_ida": round(km, 1),
            "minutos_ida_vuelta": None if costo["minutos_ida_vuelta"] is None else round(costo["minutos_ida_vuelta"]),
            **({"tiempo_supuesto": True} if costo.get("tiempo_supuesto") else {}),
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
