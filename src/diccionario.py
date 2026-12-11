"""Genera docs/diccionario.md desde los comentarios de la base (COMMENT ON ...).

La documentación vive junto a los datos: si una columna cambia, se cambia su comentario
en una migración y se vuelve a generar este archivo. No hay dos fuentes que se contradigan.

Uso:  python -m src.diccionario
"""
from pathlib import Path

from src.load import conectar

SALIDA = Path("docs/diccionario.md")
CAPAS = {
    "bronze": "Datos tal como llegan de Osinergmin (sin transformar).",
    "silver": "Datos limpios, tipados y validados por las reglas de calidad.",
    "gold": "Datos listos para consumir (web, análisis).",
    "ops": "Monitoreo y control: corridas, calidad y migraciones.",
}

OBJETOS = """
SELECT n.nspname, c.relname,
       CASE c.relkind WHEN 'r' THEN 'tabla' ELSE 'vista' END,
       obj_description(c.oid, 'pg_class')
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = ANY(%s) AND c.relkind IN ('r', 'v')
ORDER BY array_position(%s, n.nspname::text), c.relkind, c.relname
"""
COLUMNAS = """
SELECT a.attname, format_type(a.atttypid, a.atttypmod), NOT a.attnotnull,
       col_description(a.attrelid, a.attnum)
FROM pg_attribute a
WHERE a.attrelid = (quote_ident(%s) || '.' || quote_ident(%s))::regclass
  AND a.attnum > 0 AND NOT a.attisdropped
ORDER BY a.attnum
"""


HEREDADOS = """
SELECT a.attname, col_description(a.attrelid, a.attnum)
FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname IN ('silver', 'gold', 'ops') AND c.relkind = 'r' AND col_description(a.attrelid, a.attnum) IS NOT NULL
"""


def generar(conn) -> str:
    esquemas = list(CAPAS)
    # Las vistas repiten columnas de las tablas: si no tienen comentario propio, usan el de la tabla.
    heredados = dict(conn.execute(HEREDADOS).fetchall())
    lineas = ["# Diccionario de datos", "",
              "> Generado automáticamente con `python -m src.diccionario` desde los comentarios de la base.",
              "> No editar a mano: cambiar el comentario en una migración nueva y regenerar.", ""]
    actual = None
    for esquema, nombre, tipo, descripcion in conn.execute(OBJETOS, (esquemas, esquemas)).fetchall():
        if esquema != actual:
            actual = esquema
            lineas += [f"## Capa `{esquema}`", "", CAPAS[esquema], ""]
        lineas += [f"### `{esquema}.{nombre}` ({tipo})", "", descripcion or "_Sin descripción._", "",
                   "| Columna | Tipo | Nulos | Descripción |", "|---|---|---|---|"]
        for col, tipo_col, nulos, desc in conn.execute(COLUMNAS, (esquema, nombre)).fetchall():
            desc = desc or heredados.get(col, "")
            lineas.append(f"| `{col}` | {tipo_col} | {'sí' if nulos else 'no'} | {desc.replace('|', '/')} |")
        lineas.append("")
    return "\n".join(lineas)


def main() -> None:
    with conectar() as conn:
        texto = generar(conn)
    SALIDA.parent.mkdir(exist_ok=True)
    SALIDA.write_text(texto)
    print(f"Generado {SALIDA}: {texto.count('### ')} tablas y vistas")


if __name__ == "__main__":
    main()
