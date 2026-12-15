"""Los comandos que se usan primero mañana corren de punta a punta (con un modelo simulado)."""
from pathlib import Path

from conciliacion import __main__ as cli
from conciliacion import trazas, visor
from conciliacion.llm_falso import LLMImitaWorkflow


def test_demo_de_punta_a_punta(tmp_path, monkeypatch, capsys):
    import conciliacion.llm as llm
    monkeypatch.setattr(llm, "crear_llm", lambda *a, **k: LLMImitaWorkflow())
    monkeypatch.setattr(trazas, "CARPETA", tmp_path)
    monkeypatch.setattr(visor, "SALIDA", tmp_path / "index.html")
    assert cli.main(["demo", "E6"]) == 0
    salida = capsys.readouterr().out
    assert "ACIERTO" in salida and "no se llamó al agente" in salida  # E6 lo explica SQL
    assert list(tmp_path.glob("E6_*.json")) and (tmp_path / "index.html").exists()


def test_verificar_con_ollama_apagado(monkeypatch, capsys):
    import dataclasses

    from conciliacion import verificar as v
    monkeypatch.setattr(v, "CONFIG", dataclasses.replace(v.CONFIG, llm_proveedor="ollama",
                                                         ollama_url="http://127.0.0.1:9"))
    assert v.verificar() is False
    assert "Ollama no responde" in capsys.readouterr().out


def test_ningun_codigo_del_agente_escribe_en_el_mayor():
    """Solo el generador de datos de prueba (con el usuario administrador) inserta asientos."""
    raiz = Path(__file__).resolve().parent.parent / "conciliacion"
    culpables = [p.name for p in raiz.glob("*.py")
                 if "INSERT INTO asientos_mayor" in p.read_text(encoding="utf-8")]
    assert culpables == ["escenarios.py"]
