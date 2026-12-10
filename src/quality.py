"""QUALITY: reglas de calidad. Cada regla decide qué pasa y qué se aparta, y deja registro.

Severidades:
  bloqueante -> la corrida se detiene y no se toca silver ni gold (se lanza ErrorBloqueante).
  cuarentena -> las filas malas van a silver.cuarentena con su motivo; el resto sigue.
  aviso      -> solo se registra en ops.resultado_calidad.

Agregar una regla = una función o bloque más que llame a Revision.apartar() o agregue
un Resultado. Los umbrales viven en config.py.
"""
from dataclasses import dataclass, field

import pandas as pd

from src import config


class ErrorBloqueante(Exception):
    """Falla de calidad que impide seguir: mejor no publicar que publicar dato malo."""


@dataclass
class Resultado:
    regla: str
    severidad: str
    filas_afectadas: int
    detalle: str = ""

    @property
    def aprobada(self) -> bool:
        return self.severidad == "aviso" or self.filas_afectadas == 0


@dataclass
class Revision:
    """Lo que devuelve cada revisión: filas válidas, apartadas y resultados por regla."""
    validas: pd.DataFrame
    cuarentena: list[dict] = field(default_factory=list)
    resultados: list[Resultado] = field(default_factory=list)

    def apartar(self, mascara: pd.Series, origen: str, regla: str, detalle: str) -> None:
        """Mueve a cuarentena las filas marcadas por la máscara y registra la regla."""
        mascara = mascara.reindex(self.validas.index, fill_value=False).astype(bool)
        malas = self.validas[mascara]
        self.cuarentena += [{"origen": origen, "regla": regla, "detalle": detalle, "registro": r}
                            for r in malas.to_dict("records")]
        self.validas = self.validas[~mascara]
        self.resultados.append(Resultado(regla, "cuarentena", len(malas), detalle))


# ---------- Reglas sobre el archivo completo (reglas 1 y 7) ----------

def revisar_archivo(crudo: pd.DataFrame, filas_ultima_carga: int | None) -> list[Resultado]:
    """Lanza ErrorBloqueante si el archivo no sirve. Columnas nuevas solo avisan."""
    esperadas = {c.lower() for c in config.COLUMNAS_EXCEL}
    faltan = sorted(esperadas - set(crudo.columns))
    if faltan:
        raise ErrorBloqueante(f"columnas_esperadas: faltan {faltan}")
    nuevas = sorted(set(crudo.columns) - esperadas - {"fila"})
    resultados = [
        Resultado("columnas_esperadas", "bloqueante", 0, f"{len(esperadas)} columnas"),
        Resultado("columnas_nuevas", "aviso", len(nuevas),
                  f"se guardan en bronze: {nuevas}" if nuevas else "ninguna"),
    ]

    filas = len(crudo)
    if filas == 0:
        raise ErrorBloqueante("archivo_con_filas: el archivo no trae filas")
    if filas_ultima_carga and filas < filas_ultima_carga * config.UMBRAL_CAIDA_FILAS:
        raise ErrorBloqueante(
            f"caida_de_filas: {filas} filas frente a {filas_ultima_carga} en la última carga")
    resultados.append(Resultado("caida_de_filas", "bloqueante", 0,
                                f"{filas} filas (anterior: {filas_ultima_carga})"))
    return resultados


# ---------- Reglas sobre precios (reglas 2, 3, 4 y 5) ----------

def revisar_precios(precios: pd.DataFrame, productos: pd.DataFrame,
                    ahora: pd.Timestamp) -> Revision:
    """`productos` = catálogo silver.producto (cod_producto, precio_min, precio_max)."""
    rev = Revision(precios.copy())

    # Regla 3: producto reconocido y activo
    rev.apartar(~rev.validas["cod_producto"].isin(productos["cod_producto"]), "precio",
                "producto_reconocido", "cod_producto fuera del catálogo silver.producto")
    rev.apartar(~rev.validas["producto_activo"], "precio",
                "producto_activo", "PRODUCTO_ACTIVO = NO en el archivo")

    # Regla 2: precio legible y dentro del rango de su producto
    rango = rev.validas["cod_producto"].map(productos.set_index("cod_producto")["precio_min"]), \
        rev.validas["cod_producto"].map(productos.set_index("cod_producto")["precio_max"])
    precio = rev.validas["precio"]
    rev.apartar(precio.isna() | (precio < rango[0]) | (precio > rango[1]), "precio",
                "precio_en_rango", "precio vacío o fuera del rango del producto")

    # Regla 5a: fecha legible y no futura
    fecha = rev.validas["fecha_registro"]
    rev.apartar(fecha.isna() | (fecha > ahora), "precio",
                "fecha_no_futura", "fecha de registro vacía o futura")

    # Regla 4: sin duplicados por grifo y producto (se queda el registro más reciente)
    duplicado = (rev.validas.sort_values("fecha_registro")
                 .duplicated(["codigo_osinerg", "cod_producto"], keep="last"))
    rev.apartar(duplicado, "precio", "sin_duplicados",
                "otro registro más reciente del mismo grifo y producto")

    # Regla 5b: precio antiguo (solo aviso: se publica, en gris)
    antiguos = (ahora - rev.validas["fecha_registro"]).dt.days > config.DIAS_PRECIO_ANTIGUO
    rev.resultados.append(Resultado("precio_antiguo", "aviso", int(antiguos.sum()),
                                    f"más de {config.DIAS_PRECIO_ANTIGUO} días sin actualizar"))
    return rev


# ---------- Reglas sobre grifos (regla 6) ----------

def _dentro(df: pd.DataFrame, caja: dict) -> pd.Series:
    return df["lat"].between(*caja["lat"]) & df["lon"].between(*caja["lon"])


def revisar_grifos(grifos: pd.DataFrame) -> Revision:
    """Coordenadas dentro del Perú y, para las regiones publicadas, dentro de su caja.
    Un grifo con coordenadas dudosas NO se descarta: queda sin coordenadas (sin_cruce)
    y su punto original va a cuarentena para revisarlo."""
    rev = Revision(grifos.copy())
    g = rev.validas
    malas = g["lat"].notna() & ~_dentro(g, config.CAJA_PERU)
    for region in config.REGIONES.values():
        en_region = g["provincia"].isin(region["provincias"])
        malas |= g["lat"].notna() & en_region & ~_dentro(g, region["caja"])

    rev.cuarentena += [{"origen": "grifo", "regla": "coordenadas_validas",
                        "detalle": "fuera del Perú o fuera de la caja de su región", "registro": r}
                       for r in g[malas].to_dict("records")]
    g.loc[malas, ["lat", "lon", "capa_gis"]] = None
    g.loc[malas, "metodo_cruce"] = "sin_cruce"
    rev.resultados.append(Resultado("coordenadas_validas", "cuarentena", int(malas.sum()),
                                    "coordenadas anuladas, grifo conservado"))

    sin_cruce = int((g["metodo_cruce"] == "sin_cruce").sum())
    rev.resultados.append(Resultado("grifo_con_coordenadas", "aviso", sin_cruce,
                                    f"{sin_cruce} de {len(g)} grifos sin coordenadas"))
    return rev
