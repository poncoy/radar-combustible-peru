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
