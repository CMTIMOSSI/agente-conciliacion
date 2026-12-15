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


def test_tabla_muestra_tokens_y_si_uso_el_modelo():
    from conciliacion.evals import tabla_markdown
    filas = [{"escenario": "E2", "descripcion": "d", "modo": "hibrido", "aciertos": 1, "corridas": 1, "errores": 0,
              "falsos_culpables": 0, "pasos": 0, "costo_usd": 0, "latencia_s": 0.1, "tokens_entrada": 0, "tokens_salida": 0},
             {"escenario": "E12", "descripcion": "d", "modo": "hibrido", "aciertos": 0, "corridas": 1, "errores": 0,
              "falsos_culpables": 0, "pasos": 9, "costo_usd": 0, "latencia_s": 660, "tokens_entrada": 48000,
              "tokens_salida": 1500}]
    tabla = tabla_markdown(filas)
    assert "| no | 0.0 | 0 | 0 |" in tabla and "| sí | 9.0 | 48,000 | 1,500 |" in tabla
    assert "| hibrido | 1/2 | 49,500 |" in tabla
