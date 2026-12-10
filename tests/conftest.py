"""Muestras PEQUEÑAS y FICTICIAS, rotuladas solo para pruebas (no son datos del producto)."""
import pandas as pd
import pytest

from src.config import COLUMNAS_EXCEL


def fila_excel(**cambios) -> dict:
    base = {c: None for c in COLUMNAS_EXCEL}
    base.update({
        "NRO_REGISTRO": "900001-050-010126", "RUC": "20000000001", "RAZON": "GRIFO DE PRUEBA SAC",
        "DEPARTAMENTO": "LIMA", "PROVINCIA": "LIMA", "DISTRITO": "MIRAFLORES",
        "DIRECCION": "Av. Prueba N° 123", "FCHA_REGISTRO": "2026-12-09 10:00:00",
        "COD_PRODUCTO": "126", "PRODUCTO": "GASOHOL REGULAR", "PRECIO_VENTA": "16.50",
        "UNIDAD": "Galones", "CODIGO_OSINERG": "900001", "ACTIVIDAD": "ESTACIÓN DE SERVICIOS / GRIFOS",
        "COD_ACTIVIDAD": "050", "ULT_PRECIO_DIF_CERO": "SI", "PRODUCTO_ACTIVO": "SI",
    })
    base.update(cambios)
    return base


def a_crudo(filas: list[dict]) -> pd.DataFrame:
    """Mismo formato que devuelve transform.leer_excel."""
    df = pd.DataFrame(filas, dtype=str).rename(columns=str.lower)
    df.insert(0, "fila", range(2, len(df) + 2))
    return df


@pytest.fixture
def productos() -> pd.DataFrame:
    return pd.DataFrame({"cod_producto": ["126", "49"],
                         "precio_min": [12.0, 5.0], "precio_max": [35.0, 16.0]})


@pytest.fixture
def ahora() -> pd.Timestamp:
    return pd.Timestamp("2026-12-10 12:00", tz="America/Lima")
