from src.migrar import CARPETA, PATRON


def test_migraciones_con_nombre_valido_y_sin_versiones_repetidas():
    archivos = sorted(CARPETA.glob("*.sql"))
    versiones = [PATRON.match(a.name).group(1) for a in archivos]   # falla si un nombre es inválido
    assert versiones == sorted(set(versiones))
    assert versiones[0] == "001"
