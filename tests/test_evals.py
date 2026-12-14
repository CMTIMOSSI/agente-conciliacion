"""Etapa 3: el puntaje es estricto con montos, falsos culpables y residuo."""
from conciliacion.evals import puntuar
from conciliacion.modelos import Causa, InformeCierre, InformeCuenta


def _informe(causas, residuo=0.0, diferencia=None):
    dif = diferencia if diferencia is not None else sum(c[1] for c in causas) + residuo
    return InformeCierre(cierre_id=1, modo="hibrido", cuentas=[InformeCuenta(
        cuenta="1311", diferencia=dif, residuo_no_explicado=residuo,
        causas=[Causa(tipo=t, monto=m, evidencia=["x"], descripcion="descripción") for t, m in causas])])


ESPERADO = [{"causa": "no_contabilizada", "cuenta": "1311", "monto": 15000.0}]


def test_acierto():
    assert puntuar(_informe([("no_contabilizada", 15000)]), ESPERADO)["acierto"]


def test_falso_culpable():
    p = puntuar(_informe([("no_contabilizada", 30000), ("duplicado_sin_reversar", -15000)]), ESPERADO)
    assert not p["acierto"] and p["falsos_culpables"] == 2


def test_monto_equivocado():
    assert not puntuar(_informe([("no_contabilizada", 14000)], residuo=1000), ESPERADO)["acierto"]


def test_residuo_esperado():
    esperado = [{"causa": "residuo", "cuenta": "1311", "monto": 5000.0}]
    assert puntuar(_informe([], residuo=5000), esperado)["acierto"]
    assert not puntuar(_informe([("otra", 5000)]), esperado)["acierto"]  # inventó una causa
