"""Proveedores de LLM con una misma interfaz.

El loop del agente habla un formato propio y neutro. Cada proveedor lo traduce al de su API:
- Anthropic (Claude): bloques tool_use / tool_result.
- Ollama: tool_calls al estilo OpenAI.
Cambiar de proveedor no toca el agente: es la decisión "local vs nube" hecha configuración.

Formato neutro de mensajes:
  {"rol": "usuario", "texto": "..."}
  {"rol": "asistente", "texto": "...", "llamadas": [Llamada, ...]}
  {"rol": "resultados", "resultados": [{"id", "nombre", "contenido", "es_error"}]}
"""
import json
import uuid
from dataclasses import dataclass, field

from .config import CONFIG, PRECIOS_USD_POR_MTOK


@dataclass
class Llamada:
    id: str
    nombre: str
    argumentos: dict


@dataclass
class Respuesta:
    texto: str = ""
    llamadas: list[Llamada] = field(default_factory=list)
    tokens_entrada: int = 0
    tokens_salida: int = 0


class LLM:
    nombre = "base"
    modelo = ""

    def responder(self, sistema: str, mensajes: list[dict], herramientas: list[dict],
                  forzar: str | None = None) -> Respuesta:
        raise NotImplementedError

    def costo_usd(self, tokens_entrada: int, tokens_salida: int) -> float:
        precio = PRECIOS_USD_POR_MTOK.get(self.modelo)
        if not precio:
            return 0.0
        return round(tokens_entrada / 1e6 * precio[0] + tokens_salida / 1e6 * precio[1], 5)


class ClaudeLLM(LLM):
    nombre = "anthropic"

    def __init__(self, modelo: str | None = None):
        import anthropic
        self.cliente = anthropic.Anthropic()  # lee ANTHROPIC_API_KEY
        self.modelo = modelo or CONFIG.anthropic_modelo

    @staticmethod
    def _mensajes(mensajes):
        salida = []
        for m in mensajes:
            if m["rol"] == "usuario":
                salida.append({"role": "user", "content": m["texto"]})
            elif m["rol"] == "asistente":
                bloques = [{"type": "text", "text": m["texto"]}] if m.get("texto") else []
                bloques += [{"type": "tool_use", "id": l.id, "name": l.nombre, "input": l.argumentos}
                            for l in m.get("llamadas", [])]
                if not bloques:  # la API rechaza un mensaje del asistente vacío
                    bloques = [{"type": "text", "text": "(sin respuesta)"}]
                salida.append({"role": "assistant", "content": bloques})
            elif m["rol"] == "resultados":
                salida.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": r["id"], "content": r["contenido"],
                     "is_error": r["es_error"]} for r in m["resultados"]]})
        return salida

    def responder(self, sistema, mensajes, herramientas, forzar=None):
        resp = self.cliente.messages.create(
            model=self.modelo, max_tokens=4096, system=sistema,
            messages=self._mensajes(mensajes), tools=herramientas,
            tool_choice={"type": "tool", "name": forzar} if forzar else {"type": "auto"},
        )
        r = Respuesta(tokens_entrada=resp.usage.input_tokens, tokens_salida=resp.usage.output_tokens)
        for bloque in resp.content:
            if bloque.type == "text":
                r.texto += bloque.text
            elif bloque.type == "tool_use":
                r.llamadas.append(Llamada(bloque.id, bloque.name, dict(bloque.input)))
        return r


class OllamaLLM(LLM):
    nombre = "ollama"

    def __init__(self, modelo: str | None = None):
        import httpx
        self.http = httpx.Client(base_url=CONFIG.ollama_url, timeout=900)
        self.modelo = modelo or CONFIG.ollama_modelo

    @staticmethod
    def _mensajes(sistema, mensajes):
        salida = [{"role": "system", "content": sistema}]
        for m in mensajes:
            if m["rol"] == "usuario":
                salida.append({"role": "user", "content": m["texto"]})
            elif m["rol"] == "asistente":
                salida.append({"role": "assistant", "content": m.get("texto", ""),
                               "tool_calls": [{"function": {"name": l.nombre, "arguments": l.argumentos}}
                                              for l in m.get("llamadas", [])]})
            elif m["rol"] == "resultados":
                for r in m["resultados"]:
                    salida.append({"role": "tool", "tool_name": r["nombre"], "content": r["contenido"]})
        return salida

    def responder(self, sistema, mensajes, herramientas, forzar=None):
        tools = [{"type": "function", "function": {
            "name": h["name"], "description": h["description"], "parameters": h["input_schema"]}}
            for h in herramientas]
        if forzar:  # Ollama no permite forzar una herramienta: se deja solo esa y se pide en el sistema
            sistema += f"\n\nAHORA: respondé únicamente llamando a la herramienta {forzar}."
        resp = self.http.post("/api/chat", json={
            "model": self.modelo, "messages": self._mensajes(sistema, mensajes), "tools": tools,
            "stream": False, "keep_alive": "30m",
            "options": {"temperature": 0, "num_ctx": CONFIG.ollama_num_ctx},
        })
        resp.raise_for_status()
        data = resp.json()
        msg = data.get("message", {})
        r = Respuesta(texto=msg.get("content", ""), tokens_entrada=data.get("prompt_eval_count", 0),
                      tokens_salida=data.get("eval_count", 0))
        for tc in msg.get("tool_calls") or []:
            args = tc["function"].get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            r.llamadas.append(Llamada(f"call_{uuid.uuid4().hex[:8]}", tc["function"]["name"], args))
        if not r.llamadas:
            # Modelos chicos a veces escriben la llamada en el texto en lugar de usar tool_calls.
            nombres = {h["name"] for h in herramientas}
            r.llamadas = llamadas_en_texto(r.texto, nombres)
        return r


def llamadas_en_texto(texto: str, nombres: set[str]) -> list[Llamada]:
    """Rescata llamadas escritas como JSON en el texto: <tool_call>{...}</tool_call> o ```json {...}```."""
    llamadas = []
    decoder = json.JSONDecoder()
    i = 0
    while (i := texto.find("{", i)) != -1:
        try:
            obj, fin = decoder.raw_decode(texto, i)
        except json.JSONDecodeError:
            i += 1
            continue
        if isinstance(obj, dict) and obj.get("name") in nombres:
            args = obj.get("arguments", obj.get("parameters", {}))
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            llamadas.append(Llamada(f"txt_{uuid.uuid4().hex[:8]}", obj["name"], args or {}))
        i = fin
    return llamadas


def crear_llm(proveedor: str | None = None, modelo: str | None = None) -> LLM:
    proveedor = proveedor or CONFIG.llm_proveedor
    if proveedor == "anthropic":
        return ClaudeLLM(modelo)
    if proveedor == "ollama":
        return OllamaLLM(modelo)
    raise ValueError(f"Proveedor desconocido: {proveedor} (anthropic | ollama)")
