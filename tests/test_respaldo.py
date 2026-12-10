from datetime import datetime, timezone

from src import respaldo
from src.extract import Archivo


def test_respaldo_por_fecha_y_sin_duplicar(tmp_path):
    archivo = Archivo(b"contenido", "http://x", "abcdef1234567890",
                      datetime(2026, 12, 10, 19, 0, tzinfo=timezone.utc))   # 14:00 en Lima
    ruta = respaldo.guardar(archivo, "precios", base=tmp_path)
    assert ruta == tmp_path / "precios/2026/12/2026-12-10T1400_abcdef12.xlsx"
    assert ruta.read_bytes() == b"contenido"
    assert respaldo.guardar(archivo, "precios", base=tmp_path) == ruta     # repetir no duplica
    assert len(list(tmp_path.rglob("*.xlsx"))) == 1
