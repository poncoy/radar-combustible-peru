"""PUBLISH: exporta la capa gold a un JSON estático que consume la web.

La web NO consulta la base: lee este archivo. Ventajas: costo cero, rápido,
y la base nunca queda expuesta a internet.

Uso:  python -m src.publish            -> web/data/precios.json
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from src import config
from src.load import conectar

SALIDA = Path("web/data/precios.json")
FACTOR_RODEO = Path("analisis/factor_rodeo.json")     # calibrado con analisis/factor_rodeo.py
FUENTES = [
    {"nombre": "Osinergmin – SCOP, Últimos precios registrados",
     "url": "https://www.osinergmin.gob.pe/empresas/hidrocarburos/scop/documentos-scop"},
    {"nombre": "Osinergmin – Servicio ArcGIS de hidrocarburos líquidos (ubicación)",
     "url": "https://gisem.osinergmin.gob.pe/serverosih/rest/services/Hidrocarburos_Liquidos/HIDROCARBUROS_LIQUIDOS/MapServer"},
]


def _provincias() -> list[str]:
    return sorted({p for r in config.REGIONES.values() for p in r["provincias"]})


def _factor_rodeo() -> dict | None:
    """Factor km por calles / km en línea recta, por tramo de distancia (None = línea recta)."""
    if not FACTOR_RODEO.exists():
        return None
    f = json.loads(FACTOR_RODEO.read_text())
    return {"por_tramo": [{"hasta_km": t["hasta_km"], "factor": t["factor"]} for t in f["por_tramo"]],
            "n_pares": f["n_pares"], "fecha": f["fecha"],
            "error_pct": f["error_medio_con_factor_pct"],
            "velocidad_sin_trafico_kmh": f["velocidad_media_sin_trafico_kmh"]}


def fecha_lima(momento: datetime) -> str:
    """Día del precio en Lima. La base entrega UTC: pasadas las 19:00 sería "mañana"."""
    return momento.astimezone(ZoneInfo(config.ZONA_HORARIA)).date().isoformat()


def generar(conn) -> dict:
    filas = conn.execute("""
        SELECT codigo_osinerg, razon_social, distrito, direccion, lat, lon,
               cod_producto, producto, unidad, precio::float, fecha_registro
        FROM gold.precio_vigente
        WHERE provincia = ANY(%s)
        ORDER BY codigo_osinerg, cod_producto""", (_provincias(),)).fetchall()

    grifos = {}
    for cod, nombre, distrito, direccion, lat, lon, cod_p, _producto, _unidad, precio, fecha in filas:
        g = grifos.setdefault(cod, {"id": cod, "nombre": nombre, "distrito": distrito,
                                    "direccion": direccion, "lat": round(lat, 5),
                                    "lon": round(lon, 5), "precios": {}})
        g["precios"][cod_p] = {"precio": precio, "fecha": fecha_lima(fecha)}

    # Catálogo para el usuario: nombre común, grupo y orden (silver.producto).
    # Solo combustibles que venden al menos N grifos de la región.
    conteo = {}
    for g in grifos.values():
        for cod_p in g["precios"]:
            conteo[cod_p] = conteo.get(cod_p, 0) + 1
    productos = [
        {"codigo": c, "nombre": n, "grupo": gr, "unidad": u, "grifos": conteo[c]}
        for c, n, gr, u in conn.execute("""
            SELECT cod_producto, nombre_publico, grupo, unidad FROM silver.producto
            ORDER BY orden""").fetchall()
        if conteo.get(c, 0) >= config.MIN_GRIFOS_POR_PRODUCTO
    ]

    # Distritos: punto central (promedio de sus grifos) para quien no comparte ubicación.
    por_distrito = {}
    for g in grifos.values():
        por_distrito.setdefault(g["distrito"], []).append((g["lat"], g["lon"]))
    distritos = [{"nombre": d, "lat": round(sum(p[0] for p in pts) / len(pts), 5),
                  "lon": round(sum(p[1] for p in pts) / len(pts), 5)}
                 for d, pts in sorted(por_distrito.items())]

    corrida = conn.execute("""
        SELECT max(fin) FILTER (WHERE estado IN ('ok', 'sin_cambios')),
               max(fin) FILTER (WHERE estado = 'ok')
        FROM ops.corrida WHERE fuente = 'precios'""").fetchone()
    archivo = conn.execute("""
        SELECT modificado_en FROM bronze.archivo WHERE fuente = 'precios'
        ORDER BY cargado_en DESC LIMIT 1""").fetchone()

    lima = ZoneInfo(config.ZONA_HORARIA)
    iso = lambda t: t.astimezone(lima).isoformat(timespec="minutes") if t else None
    return {
        "meta": {
            "generado_en": datetime.now(lima).isoformat(timespec="minutes"),
            "ultima_corrida": iso(corrida[0]),
            "ultima_carga_con_cambios": iso(corrida[1]),
            "archivo_fuente_modificado": iso(archivo[0]) if archivo else None,
            "regiones": [r["nombre"] for r in config.REGIONES.values()],
            "dias_precio_antiguo": config.DIAS_PRECIO_ANTIGUO,
            "grifos": len(grifos),
            "precios": len(filas),
            "fuentes": FUENTES,
            "factor_rodeo": _factor_rodeo(),
        },
        "productos": productos,
        "distritos": distritos,
        "grifos": list(grifos.values()),
    }


def main() -> int:
    with conectar() as conn:
        datos = generar(conn)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(datos, ensure_ascii=False, separators=(",", ":")))
    print(f"Publicado {SALIDA}: {datos['meta']['grifos']} grifos, {datos['meta']['precios']} precios, "
          f"{SALIDA.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
