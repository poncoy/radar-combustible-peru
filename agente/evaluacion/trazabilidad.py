"""¿Todo lo que dice la respuesta está respaldado por lo que devolvieron las herramientas?

Revisa cuatro clases de afirmaciones: cifras en soles, nombres de grifos y direcciones, fechas y
cantidades con unidad (km, minutos, horas, galones, m³, número de grifos).
Es una revisión por reglas: atrapa datos inventados o cambiados, no garantiza que la redacción sea perfecta.
"""
import re
import unicodedata

MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
         "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
SOLES = re.compile(r"S/\.?\s*-?\s*(\d+(?:\.\d+)?)")
CANTIDAD = re.compile(r"(\d+(?:[.,]\d+)?)\s*(km|kil[oó]metros?|min(?:utos?)?|horas?|h\b|galones?|gal\b|m³|m3|grifos?)", re.I)
FECHA_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
FECHA_BARRA = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b")
FECHA_TEXTO = re.compile(r"\b(\d{1,2}) de (" + "|".join(MESES) + r")(?: de (\d{4}))?\b", re.I)
_TOKEN = r"[A-ZÁÉÍÓÚÑ0-9][A-ZÁÉÍÓÚÑ0-9.&'-]*(?![a-záéíóúñ])"
NOMBRE_MAYUS = re.compile(rf"(?<![\w])(?:{_TOKEN}\s+)+{_TOKEN}")
NEGRITA = re.compile(r"\*\*([^*]+)\*\*")
DIRECCION = re.compile(r"\b(?:Av\.?|Avenida|Jr\.?|Jir[oó]n|Calle|Ca\.|Psje\.?|Pasaje|Carretera|Prolong\w*|Urb\.?)\s[^,()\n;]+", re.I)


def plano(texto: str) -> str:
    sin = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().upper()
    return " ".join(re.sub(r"[^A-Z0-9]+", " ", sin).split())


def _recorrer(valor, textos: list, numeros: set, fechas: set) -> None:
    if isinstance(valor, dict):
        if isinstance(valor.get("horas_desde_ultima_revision"), (int, float)):      # "hace 18 minutos"
            numeros.add(round(valor["horas_desde_ultima_revision"] * 60))
        for v in valor.values():
            _recorrer(v, textos, numeros, fechas)
    elif isinstance(valor, list):
        for v in valor:
            _recorrer(v, textos, numeros, fechas)
    elif isinstance(valor, bool):
        pass
    elif isinstance(valor, (int, float)):
        numeros.add(round(abs(float(valor)), 2))
    elif isinstance(valor, str):
        textos.append(valor)
        for a, m, d in FECHA_ISO.findall(valor):
            fechas.add((int(a), int(m), int(d)))
        for d, m, a in FECHA_BARRA.findall(valor):      # "martes 15/12": sin año
            fechas.add((int(a or 0), int(m), int(d)))


def respaldo(resultados: list, contexto: list[str]) -> dict:
    """Junta lo que sí se puede decir: lo devuelto por las herramientas y lo que dijo el usuario."""
    textos, numeros, fechas = [], set(), set()
    _recorrer(resultados, textos, numeros, fechas)
    textos += contexto
    for t in contexto:
        numeros |= {round(float(x.replace(",", ".")), 2) for x in re.findall(r"\d+(?:[.,]\d+)?", t)}
    return {"texto": " | ".join(plano(t) for t in textos), "numeros": numeros, "fechas": fechas}


def _esta(numero: float, numeros: set, redondeo: bool = False) -> bool:
    """Igual al dato (a 2 decimales). Con redondeo=True también vale el entero más cercano."""
    return any(abs(numero - n) <= 0.006 or (redondeo and abs(numero - n) < 0.5) for n in numeros)


def sin_respaldo(texto: str, resultados: list, contexto: list[str]) -> list[str]:
    """Lista de afirmaciones de la respuesta que no salen de los datos (vacía = todo respaldado)."""
    base = respaldo(resultados, contexto)
    problemas = []
    for x in SOLES.findall(texto):
        if not _esta(float(x), base["numeros"]):
            problemas.append(f"cifra S/ {x}")
    for x, unidad in CANTIDAD.findall(texto):
        if not _esta(float(x.replace(",", ".")), base["numeros"], redondeo=not x.replace(",", ".").count(".")):
            problemas.append(f"cantidad {x} {unidad}")
    anio = max((a for a, _, _ in base["fechas"]), default=None)
    for a, m, d in FECHA_ISO.findall(texto):
        if (int(a), int(m), int(d)) not in base["fechas"]:
            problemas.append(f"fecha {a}-{m}-{d}")
    for d, m, a in FECHA_BARRA.findall(texto):
        if not any((x[1], x[2]) == (int(m), int(d)) and (not a or x[0] == int(a)) for x in base["fechas"]):
            problemas.append(f"fecha {d}/{m}")
    for d, mes, a in FECHA_TEXTO.findall(texto):
        if not any((x[1], x[2]) == (MESES[mes.lower()], int(d)) for x in base["fechas"]):
            problemas.append(f"fecha {d} de {mes}")
    direcciones = {d.strip(" .:") for d in DIRECCION.findall(texto)}
    candidatos = set(NEGRITA.findall(texto)) | set(NOMBRE_MAYUS.findall(texto)) | set(DIRECCION.findall(texto))
    for c in candidatos:
        c = c.strip(" .:")
        if sum(ch.isalpha() for ch in c) < 3 or c.startswith(("S/", "$")) or re.fullmatch(r"[\d\s.,:/%-]+", c):
            continue
        if SOLES.search(c) or CANTIDAD.search(c) or FECHA_ISO.search(c) or FECHA_BARRA.search(c):
            continue
        if not plano(c) or c == c.lower():      # frases en minúscula ("**qué distrito**") no son nombres
            continue
        if c in direcciones:        # una dirección puede abreviarse: cada palabra debe existir en los datos
            ok = all(w in base["texto"].split() for w in plano(c).split() if len(w) > 3 or w.isdigit())
        else:
            ok = plano(c) in base["texto"]
        if not ok:
            problemas.append(f"nombre o dirección «{c}»")
    return problemas
