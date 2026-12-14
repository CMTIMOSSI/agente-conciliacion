"""Etapa 1: el generador es reproducible y cada escenario genera exactamente la diferencia esperada."""
import pytest

from conciliacion import escenarios
from conciliacion.deterministico import diferencias


def test_misma_semilla_mismos_datos():
    a, b = escenarios.construir("E6"), escenarios.construir("E6")
    assert a.asientos == b.asientos
    assert a.operaciones == b.operaciones
    assert a.esperados == b.esperados


@pytest.mark.parametrize("esc", escenarios.ESCENARIOS)
def test_diferencia_igual_a_la_esperada(esc, conn_admin):
    libro = escenarios.cargar(esc)
    esperado = {}
    for e in libro.esperados:
        esperado[e["cuenta"]] = esperado.get(e["cuenta"], 0) + e["monto"]
    real = {d["cuenta"]: d["diferencia"] for d in diferencias(conn_admin, 1)}
    for cuenta, dif in real.items():
        assert dif == pytest.approx(esperado.get(cuenta, 0), abs=0.01), cuenta


def test_e9_concilia_perfecto(conn_admin):
    escenarios.cargar("E9")
    assert all(abs(d["diferencia"]) < 0.01 for d in diferencias(conn_admin, 1))


def test_cada_asiento_esta_balanceado():
    libro = escenarios.construir("E7")
    por_asiento = {}
    for a in libro.asientos:
        por_asiento[a["nro_asiento"]] = por_asiento.get(a["nro_asiento"], 0) + a["debe"] - a["haber"]
    assert all(abs(v) < 0.01 for v in por_asiento.values())
