from agente.evaluacion.trazabilidad import sin_respaldo

RES = [{"combustible": "GLP vehicular", "distrito": "LINCE",
        "mejor_precio_final": [{"grifo": "ENERGIGAS SAC", "direccion": "AV. MANCO CAPAC N° 1189",
                                "precio_final": 8.62, "precio_surtidor": 8.09, "km_por_calles": 2.4,
                                "minutos_ida_vuelta": 13, "fecha_precio": "2026-12-14"}],
        "grifos_en_radio": 48}]
BIEN = ("**ENERGIGAS SAC** (Av. Manco Cápac N° 1189): S/ 8.62 por galón (surtidor S/ 8.09), "
        "a 2.4 km, 13 min, precio del 14/12/2026. Hay 48 grifos en el radio.")


def test_respuesta_respaldada_no_tiene_problemas():
    assert sin_respaldo(BIEN, RES, ["¿Dónde cargo GLP cerca de Lince?"]) == []


def test_atrapa_cada_clase_de_dato_inventado():
    for malo, esperado in [(BIEN.replace("8.62", "8.20"), "cifra"),
                           (BIEN.replace("2.4 km", "1.1 km"), "cantidad"),
                           (BIEN.replace("13 min", "40 min"), "cantidad"),
                           (BIEN.replace("14/12/2026", "13/12/2026"), "fecha"),
                           (BIEN.replace("2026-12-14", "x").replace("14/12/2026", "2026-12-10"), "fecha"),
                           (BIEN.replace("ENERGIGAS SAC", "PETROPERU CENTRAL"), "nombre"),
                           (BIEN.replace("Manco Cápac N° 1189", "Arequipa N° 500"), "nombre"),
                           (BIEN.replace("48 grifos", "60 grifos"), "cantidad")]:
        assert any(p.startswith(esperado) for p in sin_respaldo(malo, RES, [])), malo


def test_lo_que_dijo_el_usuario_cuenta_como_respaldo():
    assert sin_respaldo("Con 5 galones y S/ 2.00.", RES, ["Cargo 5 galones, el GLP está a S/ 2.00"]) == []


def test_una_direccion_abreviada_sigue_respaldada_y_una_cambiada_no():
    res = [{"direccion": "AV. NICOLAS AYLLON MZ. 306, ESQ. CON AV. MEXICO"}]
    assert sin_respaldo("En Av. Nicolás Ayllón con Av. México.", res, []) == []
    assert sin_respaldo("En Av. Javier Prado.", res, [])


def test_fecha_con_hora_y_minutos_derivados_de_horas():
    res = [{"ultima_revision": "2026-12-15T14:23-05:00", "horas_desde_ultima_revision": 0.3}]
    assert sin_respaldo("Se revisó el 15/12 hace 18 minutos.", res, []) == []


def test_fecha_escrita_con_dia_de_la_semana():
    res = [{"datos_actualizados": "martes 15/12 a las 6:23 PM"}]
    assert sin_respaldo("Actualizado: martes 15/12 a las 6:23 PM", res, []) == []
    assert sin_respaldo("Actualizado: lunes 14/12", res, [])
