"""Respaldo de los archivos originales fuera de la base de datos.

Cada archivo NUEVO (hash distinto) se guarda en:
    data/respaldo/<fuente>/AAAA/MM/AAAA-MM-DDTHHMM_<hash8>.<ext>
- En local: queda en esa carpeta (excluida de git).
- En GitHub Actions: el workflow sube la carpeta como artifact (copia fuera de Neon).
"""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from src import config
from src.extract import Archivo

EXTENSIONES = {"precios": "xlsx", "grifos": "json"}


def ruta_respaldo(archivo: Archivo, fuente: str, base: Path | None = None) -> Path:
    """Fecha = la de modificación en el servidor; si no la hay, la hora actual de Lima."""
    fecha = (archivo.modificado_en or datetime.now(ZoneInfo(config.ZONA_HORARIA)))
    fecha = fecha.astimezone(ZoneInfo(config.ZONA_HORARIA))
    nombre = f"{fecha:%Y-%m-%dT%H%M}_{archivo.hash[:8]}.{EXTENSIONES.get(fuente, 'bin')}"
    return (base or Path(config.CARPETA_RESPALDO)) / fuente / f"{fecha:%Y}" / f"{fecha:%m}" / nombre


def guardar(archivo: Archivo, fuente: str, base: Path | None = None) -> Path:
    ruta = ruta_respaldo(archivo, fuente, base)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if not ruta.exists():                     # mismo hash = mismo archivo: no se duplica
        ruta.write_bytes(archivo.contenido)
    return ruta
