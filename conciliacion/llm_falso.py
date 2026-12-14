"""LLMs falsos para probar el loop sin gastar tokens ni depender de un modelo.

No prueban inteligencia: prueban la mecánica (herramientas, validación, límites, evals).
"""
import json

from .llm import LLM, Llamada, Respuesta


class LLMGuion(LLM):
    """Devuelve respuestas preparadas, en orden. Si se acaban, repite la última."""
    nombre = "guion"
    modelo = "guion"

    def __init__(self, respuestas: list):
        self.respuestas = respuestas
        self.llamadas_recibidas = []

    def responder(self, sistema, mensajes, herramientas, forzar=None):
        self.llamadas_recibidas.append({"herramientas": [h["name"] for h in herramientas],
                                        "forzar": forzar})
        i = min(len(self.llamadas_recibidas) - 1, len(self.respuestas) - 1)
        r = self.respuestas[i]
        return r(mensajes) if callable(r) else r


class LLMImitaWorkflow(LLM):
    """Hace lo mismo que el workflow, pero a través del loop: sirve para probar el circuito completo."""
    nombre = "falso"
    modelo = "falso"

    def responder(self, sistema, mensajes, herramientas, forzar=None):
        if len(mensajes) == 1:
            return Respuesta(llamadas=[Llamada("c1", "obtener_diferencias", {"cierre_id": 1})],
                             tokens_entrada=1000, tokens_salida=50)
        datos = json.loads(mensajes[2]["resultados"][0]["contenido"])
        cuentas = []
        for d in datos["diferencias"]:
            if abs(d["diferencia"]) < 0.01:
                continue
            causas = [{"tipo": h["tipo"], "monto": h["efecto"][d["cuenta"]], "evidencia": h["evidencia"],
                       "descripcion": h["descripcion"]}
                      for h in datos["hallazgos_chequeos"] if abs(h["efecto"].get(d["cuenta"], 0)) >= 0.01]
            cuentas.append({"cuenta": d["cuenta"], "diferencia": d["diferencia"], "causas": causas,
                            "residuo_no_explicado": round(d["diferencia"] - sum(c["monto"] for c in causas), 2)})
        return Respuesta(llamadas=[Llamada("c2", "entregar_informe",
                                           {"cuentas": cuentas, "resumen": "Imitación del workflow."})],
                         tokens_entrada=2000, tokens_salida=300)
