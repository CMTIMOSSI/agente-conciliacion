"""Trazas de investigación: el registro auditable de qué hizo el agente y por qué.

Cada investigación (demo o evals) se guarda como JSON en trazas/. El visor las lee.
"""
import json
from datetime import datetime
from pathlib import Path

from .config import RAIZ

CARPETA = RAIZ / "trazas"


def armar(escenario: str, descripcion: str, modelo: str, diferencias: list[dict], pasos: list[dict],
          informe, workflow, esperado: list[dict], puntaje: dict, origen: str) -> dict:
    return {
        "version": 1,
        "origen": origen,  # "demo", "evals" o "ejemplo"
        "escenario": escenario,
        "descripcion": descripcion,
        "modelo": modelo,
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "diferencias": [d for d in diferencias if abs(d["diferencia"]) >= 0.01],
        "pasos": pasos,
        "informe": informe.model_dump(),
        "workflow": workflow.model_dump() if workflow else None,
        "esperado": esperado,
        "puntaje": puntaje,
    }


def guardar(traza: dict, subcarpeta: str = "") -> Path:
    carpeta = CARPETA / subcarpeta if subcarpeta else CARPETA
    carpeta.mkdir(parents=True, exist_ok=True)
    modelo = traza["modelo"].replace("/", "_").replace(":", "-")
    ruta = carpeta / f"{traza['escenario']}_{modelo}_{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    ruta.write_text(json.dumps(traza, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return ruta


def leer_todas() -> list[dict]:
    trazas = []
    for ruta in sorted(CARPETA.rglob("*.json")):
        try:
            t = json.loads(ruta.read_text(encoding="utf-8"))
            t["_archivo"] = str(ruta.relative_to(RAIZ))
            trazas.append(t)
        except (json.JSONDecodeError, OSError):
            continue
    return trazas


def narrar(paso: dict) -> str:
    """Una línea legible por paso, para la demo en consola."""
    if paso["tipo"] == "modelo":
        pensamiento = (paso["texto"] or "").strip().replace("\n", " ")
        pide = ", ".join(paso["pide"]) or "nada"
        extra = f" — «{pensamiento[:160]}»" if pensamiento else ""
        return f"  🧠 Modelo ({paso['segundos']}s) decide: {pide}{extra}"
    if paso["tipo"] == "herramienta":
        args = ", ".join(f"{k}={v}" for k, v in paso["argumentos"].items())
        estado = "⚠️ error" if paso["es_error"] else "ok"
        return f"  🔧 [{paso['paso']}] {paso['nombre']}({args}) → {estado}"
    if paso["tipo"] == "entrega":
        return "  📄 Informe " + ("RECHAZADO: " + paso["resultado"][:200] if paso["es_error"] else "aceptado")
    return f"  ⏰ {paso.get('texto', '')}"
