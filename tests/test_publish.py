from datetime import datetime, timezone

from src.publish import fecha_lima


def test_la_fecha_publicada_es_la_de_lima():
    assert fecha_lima(datetime(2026, 12, 15, 2, 56, tzinfo=timezone.utc)) == "2026-12-14"
    assert fecha_lima(datetime(2026, 12, 15, 5, 0, tzinfo=timezone.utc)) == "2026-12-15"
