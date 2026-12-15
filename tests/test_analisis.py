"""Etapa 3: el análisis de errores clasifica cada falla en el primer punto donde se rompe,
y las evals siguen aunque una corrida explote."""
from conciliacion import evals
from conciliacion.analisis import _clasificar
from conciliacion.llm_falso import LLMGuion

ESP = [{"causa": "parametria_incorrecta", "cuenta": "1311", "monto": -117000.0}]


def _t(causas, incompleto=False, pasos=None, acierto=False, falsos=0):
    return {"puntaje": {"acierto": acierto, "falsos_culpables": falsos}, "esperado": ESP,
            "pasos": pasos if pasos is not None else [{"tipo": "herramienta", "nombre": "x"}],
            "informe": {"incompleto": incompleto,
                        "cuentas": [{"cuenta": "1311", "causas": [
                            {"tipo": t, "monto": m} for t, m in causas]}]}}


def test_clasificacion():
    assert _clasificar(_t([], acierto=True)) is None
    assert _clasificar(_t([], incompleto=True, pasos=[])) == "no_uso_herramientas"
    assert _clasificar(_t([], incompleto=True)) == "informe_invalido"
    assert _clasificar(_t([], pasos=[{"tipo": "modelo", "forzado": True}])) == "limite_de_pasos"
    assert _clasificar(_t([("otra", -117000)])) == "tipo_equivocado"
    assert _clasificar(_t([("parametria_incorrecta", -100000)])) == "monto_equivocado"
    assert _clasificar(_t([])) == "no_encontro"
    assert _clasificar(_t([("parametria_incorrecta", -117000), ("otra", 5)], falsos=1)) == "falso_culpable"


class LLMQueExplota(LLMGuion):
    def responder(self, *a, **k):
        raise ConnectionError("Ollama no responde")


def test_evals_sigue_si_una_corrida_falla(tmp_path, monkeypatch):
    from conciliacion import trazas
    monkeypatch.setattr(trazas, "CARPETA", tmp_path)  # no ensuciar trazas/ del repo
    guardados = []
    filas = evals.correr(("hibrido",), ["E5", "E9"], 1, LLMQueExplota([]),
                         al_terminar_escenario=lambda f: guardados.append(len(f)))
    e3, e9 = filas  # E5: queda residuo, se llama al modelo (y explota)
    assert e3["errores"] == 1 and e3["aciertos"] == 0
    assert e9["errores"] == 0 and e9["aciertos"] == 1  # sin diferencia no llama al LLM
    assert guardados == [1, 2]  # guardó el avance después de cada escenario
