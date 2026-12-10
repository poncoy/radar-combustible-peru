"""Migraciones versionadas de la base (mismo principio que Flyway o Alembic, en 50 líneas).

- Cada cambio de estructura es un archivo nuevo sql/migraciones/VNNN__descripcion.sql.
- Se aplica una sola vez, en orden, y queda registrado en ops.migracion.
- Una migración ya aplicada NO se edita: si su contenido cambia, se detiene con error.
  Para agregar una columna se crea V007__..., no se toca V004.

Uso:  python -m src.migrar
"""
import hashlib
import re
import sys
from pathlib import Path

from src.load import conectar

CARPETA = Path(__file__).resolve().parent.parent / "sql" / "migraciones"
PATRON = re.compile(r"^V(\d{3})__(.+)\.sql$")


def pendientes(aplicadas: dict[str, str]) -> list[tuple[str, Path, str]]:
    """Migraciones que faltan, en orden. Valida que las aplicadas no hayan cambiado."""
    resultado = []
    for archivo in sorted(CARPETA.glob("V*.sql")):
        m = PATRON.match(archivo.name)
        if not m:
            raise ValueError(f"Nombre inválido: {archivo.name} (debe ser VNNN__descripcion.sql)")
        version, checksum = m.group(1), hashlib.sha256(archivo.read_bytes()).hexdigest()
        if version in aplicadas:
            if aplicadas[version] != checksum:
                raise RuntimeError(f"{archivo.name} cambió después de aplicarse: crea una migración nueva")
            continue
        resultado.append((version, archivo, checksum))
    return resultado


def main() -> int:
    with conectar() as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS ops")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ops.migracion (
                version     text PRIMARY KEY,
                archivo     text NOT NULL,
                checksum    text NOT NULL,
                aplicada_en timestamptz NOT NULL DEFAULT now())""")
        conn.commit()
        aplicadas = dict(conn.execute("SELECT version, checksum FROM ops.migracion").fetchall())
        faltan = pendientes(aplicadas)
        for version, archivo, checksum in faltan:
            with conn.transaction():          # cada migración es todo o nada
                conn.execute(archivo.read_text())
                conn.execute("INSERT INTO ops.migracion (version, archivo, checksum) VALUES (%s, %s, %s)",
                             (version, archivo.name, checksum))
            print(f"Aplicada {archivo.name}")
    print(f"Migraciones: {len(aplicadas)} ya aplicadas, {len(faltan)} nuevas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
