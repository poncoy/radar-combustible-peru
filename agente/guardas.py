"""Controles en código sobre lo que el modelo le pide a las herramientas."""
import re


def quitar_numeros_inventados(argumentos: dict, pregunta: str) -> None:
    """Pone en 0 (= valor por defecto) los galones, el rendimiento o el peaje que el usuario nunca escribió."""
    escritos = {float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", pregunta)}
    for campo in ("galones", "rendimiento", "peaje"):
        valor = argumentos.get(campo)
        if valor and float(valor) not in escritos:
            argumentos[campo] = 0
