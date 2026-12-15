"""Etapa 1: los chequeos C1-C5 encuentran su causa y no dan falsos positivos."""
import pytest

from conciliacion import escenarios
from conciliacion.deterministico import correr_chequeos, informe_workflow


def _hallazgos(esc, conn):
    escenarios.cargar(esc)
    return correr_chequeos(conn, 1)


def test_c1_cambio_de_estado(conn_admin):
    h = _hallazgos("E1", conn_admin)
    assert [x["chequeo"] for x in h] == ["C1"]
    assert h[0]["efecto"] == {"1311": 40000, "1312": -40000}


def test_c2_duplicado(conn_admin):
    h = _hallazgos("E2", conn_admin)
    assert [x["chequeo"] for x in h] == ["C2"]
    assert h[0]["efecto"] == {"1311": -60000}


def test_c3_no_contabilizada(conn_admin):
    h = _hallazgos("E3", conn_admin)
    assert [x["chequeo"] for x in h] == ["C3"]
    assert h[0]["efecto"]["1311"] == pytest.approx(35000)


def test_c4_manual(conn_admin):
    h = _hallazgos("E4", conn_admin)
    assert [x["chequeo"] for x in h] == ["C4"]
    assert h[0]["efecto"] == {"1311": -25000}


def test_e8_duplicado_legitimo_no_es_c2(conn_admin):
    h = _hallazgos("E8", conn_admin)
    assert [x["chequeo"] for x in h] == ["C3"]  # solo la no contabilizada


@pytest.mark.parametrize("esc", ["E5", "E10", "E12"])
def test_causas_que_ningun_chequeo_ve(esc, conn_admin):
    assert _hallazgos(esc, conn_admin) == []


def test_workflow_deja_residuo_en_lo_que_no_explica(conn_admin):
    escenarios.cargar("E7")
    informe = informe_workflow(conn_admin, 1)
    residuos = {c.cuenta: c.residuo_no_explicado for c in informe.cuentas}
    assert residuos == {"1311": -117000, "1312": 117000}


def test_c5_reversa_con_fecha_contable_de_otro_periodo(conn_admin):
    """E11: la reversa del 20/11 contabilizada el 02/12. Antes ningún chequeo la veía."""
    h = _hallazgos("E11", conn_admin)
    assert [x["chequeo"] for x in h] == ["C5"]
    assert h[0]["tipo"] == "otra" and h[0]["efecto"]["1311"] == pytest.approx(-18000)
    assert h[0]["evidencia"][0].startswith("OP-") and h[0]["evidencia"][1].startswith("asiento ")


@pytest.mark.parametrize("esc", ["E1", "E2", "E3", "E4", "E5", "E6", "E7", "E8", "E9", "E10"])
def test_c5_no_da_falsos_positivos(esc, conn_admin):
    assert "C5" not in [x["chequeo"] for x in _hallazgos(esc, conn_admin)]


def test_c5_workflow_explica_e11(conn_admin):
    escenarios.cargar("E11")
    informe = informe_workflow(conn_admin, 1)
    assert informe.cuentas[0].residuo_no_explicado == 0
