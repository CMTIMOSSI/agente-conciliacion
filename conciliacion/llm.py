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
        # timeout y reintentos explícitos: sin esto, una llamada colgada espera minutos
        self.cliente = anthropic.Anthropic(timeout=CONFIG.anthropic_timeout_s, max_retries=2)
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
            model=self.modelo, max_tokens=CONFIG.anthropic_max_tokens, system=sistema,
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
        # read = máximo de espera ENTRE fragmentos (no total): mientras Ollama mande datos, se espera.
        self.http = httpx.Client(base_url=CONFIG.ollama_url,
                                 timeout=httpx.Timeout(connect=10, read=600, write=60, pool=10))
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

    def _pedir(self, payload: dict) -> dict:
        """Llama a Ollama en streaming: arma la respuesta completa y muestra el progreso,
        para distinguir "está pensando" de "está trabado"."""
        import sys
        import time
        mostrar = CONFIG.mostrar_progreso
        contenido, llamadas, final, tokens = [], [], {}, 0
        t0 = time.perf_counter()
        if mostrar:
            print("    … el modelo lee el contexto", end="", file=sys.stderr, flush=True)
        with self.http.stream("POST", "/api/chat", json=payload) as resp:
            resp.raise_for_status()
            for linea in resp.iter_lines():
                if not linea:
                    continue
                trozo = json.loads(linea)
                if "error" in trozo:
                    raise RuntimeError(f"Ollama: {trozo['error']}")
                m = trozo.get("message", {})
                if m.get("content"):
                    contenido.append(m["content"])
                llamadas += m.get("tool_calls") or []
                tokens += 1
                if mostrar and tokens % 10 == 0:
                    print(f"\r    … generando: {tokens} tokens ({time.perf_counter() - t0:.0f}s)   ",
                          end="", file=sys.stderr, flush=True)
                if trozo.get("done"):
                    final = trozo
        if mostrar:
            lectura = final.get("prompt_eval_duration", 0) / 1e9
            generacion = final.get("eval_duration", 0) / 1e9
            vel = final.get("eval_count", 0) / generacion if generacion else 0
            print(f"\r    ✓ leyó {final.get('prompt_eval_count', 0)} tokens en {lectura:.0f}s · "
                  f"generó {final.get('eval_count', 0)} a {vel:.1f} tok/s"
                  f"{' · CORTADO por el tope' if final.get('done_reason') == 'length' else ''}      ",
                  file=sys.stderr, flush=True)
        return {"message": {"content": "".join(contenido), "tool_calls": llamadas},
                "prompt_eval_count": final.get("prompt_eval_count", 0),
                "eval_count": final.get("eval_count", 0)}

    def responder(self, sistema, mensajes, herramientas, forzar=None):
        tools = [{"type": "function", "function": {
            "name": h["name"], "description": h["description"], "parameters": h["input_schema"]}}
            for h in herramientas]
        if forzar:  # Ollama no permite forzar una herramienta: se deja solo esa y se pide en el sistema
            sistema += f"\n\nAHORA: respondé únicamente llamando a la herramienta {forzar}."
        payload = {
            "model": self.modelo, "messages": self._mensajes(sistema, mensajes), "tools": tools,
            "stream": True, "keep_alive": "30m",
            "options": {"temperature": 0, "num_ctx": CONFIG.ollama_num_ctx,
                        "num_predict": CONFIG.ollama_num_predict},  # tope: un modelo trabado no genera sin fin
        }
        if CONFIG.ollama_think in ("true", "false"):  # solo para modelos con razonamiento
            payload["think"] = CONFIG.ollama_think == "true"
        data = self._pedir(payload)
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
