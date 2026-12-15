"""Etapa 2.4: la traducción del formato neutro al de cada API (sin llamar a las APIs)."""
from types import SimpleNamespace

from conciliacion.llm import ClaudeLLM, Llamada, OllamaLLM

MENSAJES = [
    {"rol": "usuario", "texto": "Investigá"},
    {"rol": "asistente", "texto": "Busco", "llamadas": [Llamada("t1", "buscar_asientos", {"cuenta": "1311"})]},
    {"rol": "resultados", "resultados": [{"id": "t1", "nombre": "buscar_asientos",
                                          "contenido": "{}", "es_error": False}]},
]
HERRAMIENTA = [{"name": "buscar_asientos", "description": "d", "input_schema": {"type": "object"}}]


def test_formato_claude():
    m = ClaudeLLM._mensajes(MENSAJES)
    assert m[1]["content"][1] == {"type": "tool_use", "id": "t1", "name": "buscar_asientos",
                                  "input": {"cuenta": "1311"}}
    assert m[2] == {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1",
                                                 "content": "{}", "is_error": False}]}


def test_claude_respuesta_y_forzado():
    llm = ClaudeLLM.__new__(ClaudeLLM)
    llm.modelo = "claude-haiku-5-5"
    enviado = {}

    def create(**kw):
        enviado.update(kw)
        return SimpleNamespace(
            usage=SimpleNamespace(input_tokens=1000, output_tokens=200),
            content=[SimpleNamespace(type="text", text="ok"),
                     SimpleNamespace(type="tool_use", id="t2", name="entregar_informe", input={"cuentas": []})])
    llm.cliente = SimpleNamespace(messages=SimpleNamespace(create=create))
    r = llm.responder("sis", MENSAJES, HERRAMIENTA, forzar="entregar_informe")
    assert enviado["tool_choice"] == {"type": "tool", "name": "entregar_informe"}
    assert r.llamadas[0].nombre == "entregar_informe" and r.texto == "ok"
    assert llm.costo_usd(r.tokens_entrada, r.tokens_salida) == round(1000 / 1e6 * 0.10 + 200 / 1e6 * 0.50, 5)


def test_formato_ollama():
    m = OllamaLLM._mensajes("sis", MENSAJES)
    assert m[0] == {"role": "system", "content": "sis"}
    assert m[2]["tool_calls"] == [{"function": {"name": "buscar_asientos", "arguments": {"cuenta": "1311"}}}]
    assert m[3] == {"role": "tool", "tool_name": "buscar_asientos", "content": "{}"}


def test_ollama_respuesta_con_argumentos_en_texto():
    llm = OllamaLLM.__new__(OllamaLLM)
    llm.modelo = "qwen2.5:7b"
    datos = {"message": {"content": "", "tool_calls": [
        {"function": {"name": "obtener_diferencias", "arguments": '{"cierre_id": 1}'}}]},
        "prompt_eval_count": 50, "eval_count": 10}
    llm._pedir = lambda payload: datos
    r = llm.responder("sis", MENSAJES, HERRAMIENTA)
    assert r.llamadas[0].argumentos == {"cierre_id": 1}
    assert llm.costo_usd(r.tokens_entrada, r.tokens_salida) == 0.0  # local: sin costo por token


def test_llamada_escrita_en_el_texto():
    from conciliacion.llm import llamadas_en_texto
    texto = 'Voy a buscar.\n<tool_call>\n{"name": "buscar_asientos", "arguments": {"cuenta": "1311"}}\n</tool_call>'
    ll = llamadas_en_texto(texto, {"buscar_asientos"})
    assert [(l.nombre, l.argumentos) for l in ll] == [("buscar_asientos", {"cuenta": "1311"})]
    assert llamadas_en_texto('{"name": "rm_rf", "arguments": {}}', {"buscar_asientos"}) == []


def test_ollama_rescata_llamada_en_texto():
    llm = OllamaLLM.__new__(OllamaLLM)
    llm.modelo = "qwen2.5:7b"
    datos = {"message": {"content": '```json\n{"name": "obtener_diferencias", "arguments": {"cierre_id": 1}}\n```'}}
    llm._pedir = lambda payload: datos
    r = llm.responder("sis", MENSAJES, [{"name": "obtener_diferencias", "description": "d",
                                         "input_schema": {"type": "object"}}])
    assert r.llamadas[0].nombre == "obtener_diferencias"


def test_claude_no_manda_mensaje_vacio():
    m = ClaudeLLM._mensajes([{"rol": "usuario", "texto": "a"}, {"rol": "asistente", "texto": "", "llamadas": []}])
    assert m[1]["content"] == [{"type": "text", "text": "(sin respuesta)"}]


def test_ollama_streaming_arma_la_respuesta(capsys):
    """Simula los fragmentos que manda Ollama y verifica que se arme la respuesta con el tope."""
    import json as _json
    from contextlib import contextmanager
    llm = OllamaLLM.__new__(OllamaLLM)
    llm.modelo = "qwen2.5:7b"
    trozos = [{"message": {"content": "Busco "}}, {"message": {"content": "asientos."}},
              {"message": {"tool_calls": [{"function": {"name": "buscar_asientos", "arguments": {"cuenta": "1311"}}}]}},
              {"done": True, "prompt_eval_count": 3000, "eval_count": 40,
               "prompt_eval_duration": 30e9, "eval_duration": 8e9}]
    enviado = {}

    @contextmanager
    def stream(metodo, url, json):
        enviado.update(json)
        yield SimpleNamespace(raise_for_status=lambda: None,
                              iter_lines=lambda: [_json.dumps(t) for t in trozos])
    llm.http = SimpleNamespace(stream=stream)
    r = llm.responder("sis", MENSAJES, HERRAMIENTA)
    assert enviado["stream"] is True and enviado["options"]["num_predict"] == 2048
    assert r.texto == "Busco asientos." and r.llamadas[0].nombre == "buscar_asientos"
    assert r.tokens_entrada == 3000 and r.tokens_salida == 40
    assert "leyó 3000 tokens" in capsys.readouterr().err


def test_ollama_think_solo_si_se_configura(monkeypatch):
    import dataclasses

    from conciliacion import llm as modulo
    llm = OllamaLLM.__new__(OllamaLLM)
    llm.modelo = "qwen3:8b"
    enviados = []
    llm._pedir = lambda payload: enviados.append(payload) or {"message": {"content": "", "tool_calls": []}}
    llm.responder("sis", MENSAJES, HERRAMIENTA)
    assert "think" not in enviados[-1]
    monkeypatch.setattr(modulo, "CONFIG", dataclasses.replace(modulo.CONFIG, ollama_think="false"))
    llm.responder("sis", MENSAJES, HERRAMIENTA)
    assert enviados[-1]["think"] is False
