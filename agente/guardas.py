"""Controles en código sobre lo que el modelo le pide a las herramientas."""
import re
import unicodedata


def _palabras(texto: str) -> set[str]:
    sin = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return set(re.findall(r"[a-z0-9]+", sin))


def quitar_lugar_u_hora_inventados(argumentos: dict, pregunta: str) -> None:
    """El lugar de partida y la hora solo valen si la persona los escribió."""
    for campo in ("lugar", "lugar_actual"):
        lugar = argumentos.get(campo)
        if lugar:
            clave = {p for p in _palabras(lugar) if len(p) > 3}
            if not clave or not clave <= _palabras(pregunta):
                argumentos[campo] = ""
    hora = argumentos.get("hora")
    if hora is not None and hora != -1:
        h = int(hora)
        escritos = {int(x) for x in re.findall(r"\d+", pregunta)}
        if not escritos & {h, h % 12, h % 12 or 12}:
            argumentos["hora"] = -1


def quitar_numeros_inventados(argumentos: dict, pregunta: str) -> None:
    """Pone en 0 (= valor por defecto) los galones, el rendimiento o el peaje que el usuario nunca escribió."""
    escritos = {float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", pregunta)}
    for campo in ("galones", "rendimiento", "peaje"):
        valor = argumentos.get(campo)
        if valor and float(valor) not in escritos:
            argumentos[campo] = 0


_COMBUSTIBLES = re.compile(r"\b(glp|gap|gnv|gas|gasohol|gasolina|diesel|petroleo|premium|regular|"
                           r"kerosene|querosene|b5|db5|84|90|95|97|98)\b")


def dijo_combustible(pregunta: str) -> bool:
    """¿La persona nombró algún combustible? Si no, el modelo no puede elegirlo por ella."""
    sin_tildes = unicodedata.normalize("NFKD", pregunta.lower()).encode("ascii", "ignore").decode()
    return bool(_COMBUSTIBLES.search(sin_tildes))


_GASOLINA_O_GASOHOL = re.compile(r"\b(gasolina|gasohol)\s+(regular|premium)\b", re.I)


def respetar_gasolina_o_gasohol(args: dict, pregunta: str) -> None:
    """El modelo cambia «gasolina regular» por «gasohol regular», que es otro producto. Manda lo último que escribió la persona."""
    dichos = _GASOLINA_O_GASOHOL.findall(pregunta)
    if dichos and "combustible" in args:
        args["combustible"] = " ".join(dichos[-1]).lower()


def falta_tipo_de_gasolina(pregunta: str) -> bool:
    """¿Dijo «gasolina» o «gasohol» a secas? Entonces hay que preguntarle cuál: son cuatro productos."""
    t = pregunta.lower()
    return bool(re.search(r"\b(gasolina|gasohol)\b", t)) and not re.search(r"\b(regular|premium|84|90|95|97|98|glp|gnv)\b|di[eé]sel", t)


def respetar_gasolinas_en_lista(args: dict, pregunta: str) -> None:
    """Igual que arriba, para una lista «GLP, gasolina regular»: cada gasolina/gasohol se queda como la escribió la persona."""
    dichos = {d[1].lower(): " ".join(d).lower() for d in _GASOLINA_O_GASOHOL.findall(pregunta)}
    if not dichos or "combustibles" not in args:
        return
    cambiados = []
    for item in str(args["combustibles"]).split(","):
        m = _GASOLINA_O_GASOHOL.search(item)
        cambiados.append(dichos.get(m.group(2).lower(), item.strip()) if m else item.strip())
    args["combustibles"] = ", ".join(cambiados)


def cifras_inventadas(respuesta: str, resultados: list, contexto: list[str]) -> list[str]:
    """Cifras en soles de la respuesta que no salen de las herramientas ni de lo que escribió la persona."""
    from agente.evaluacion.trazabilidad import sin_respaldo
    return [x for x in sin_respaldo(respuesta, resultados, contexto) if x.startswith("cifra")]


def mensaje_de_ahora(pregunta: str) -> str:
    """Solo lo que la persona acaba de escribir (sin el historial que se le pega delante)."""
    return pregunta.split("Su mensaje de ahora:\n")[-1]
