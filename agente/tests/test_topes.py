"""Topes de uso del chat público."""
from agente import topes


def _con_reloj():
    ahora = [1_800_000_000.0]
    return ahora, topes.Topes(reloj=lambda: ahora[0])


def test_frena_a_quien_va_muy_rapido_y_lo_suelta_al_minuto():
    ahora, t = _con_reloj()
    assert all(t.rechazo("a") is None for _ in range(topes.POR_PERSONA_MINUTO))
    assert "rápido" in t.rechazo("a")
    assert t.rechazo("b") is None
    ahora[0] += 61
    assert t.rechazo("a") is None


def test_tope_diario_por_persona():
    ahora, t = _con_reloj()
    for _ in range(topes.POR_PERSONA_DIA):
        assert t.rechazo("a") is None
        ahora[0] += 15
    assert "máximo" in t.rechazo("a")


def test_tope_diario_total_y_se_reinicia_al_dia_siguiente():
    ahora, t = _con_reloj()
    for i in range(topes.POR_DIA):
        assert t.rechazo(str(i)) is None
    assert "todos" in t.rechazo("otra")
    ahora[0] += 86400
    assert t.rechazo("otra") is None
