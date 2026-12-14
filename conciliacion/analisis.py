"""Análisis de errores automático sobre las trazas de una corrida de evals.

Misma idea que en el proyecto RAG: cada falla se clasifica en el PRIMER punto donde se rompe.
Primero se mira cómo falla el agente; recién después se cambia el prompt o las herramientas.
"""
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from .config import RAIZ
from .trazas import CARPETA

# Orden = orden en el que se rompe una investigación. Se asigna la primera que aplica.
CATEGORIAS = {
    "no_uso_herramientas": ("No usó herramientas",
                            "El modelo contestó en texto. Probar un modelo con mejor tool use o reforzar el formato."),
    "informe_invalido": ("Nunca entregó un informe válido",
                         "Mirar los rechazos: ¿no cuadra, falta evidencia o cambió la diferencia?"),
    "limite_de_pasos": ("Se quedó sin pasos",
                        "Investigó sin foco. Ver qué consultas repitió; mejorar filtros o descripciones."),
    "falso_culpable": ("Inventó o mal atribuyó una causa",
                       "La más grave en contabilidad. Revisar la evidencia que citó contra los datos."),
    "tipo_equivocado": ("Encontró el monto pero lo clasificó mal",
                        "El razonamiento llegó; falla la taxonomía. Mejorar la descripción de los tipos."),
    "monto_equivocado": ("Encontró la causa pero cuantificó mal",
                         "¿Sumó a mano en lugar de usar los totales de las herramientas?"),
    "no_encontro": ("No encontró la causa (quedó como residuo)",
                    "No llegó a investigar lo necesario. ¿Consultó el manual? ¿Buscó fuera del período?"),
    "residuo_incorrecto": ("Residuo distinto del esperado", "Revisar el cuadre por cuenta."),
}


def _clasificar(t: dict) -> str | None:
    p, inf = t["puntaje"], t["informe"]
    if p.get("acierto"):
        return None
    pasos = t["pasos"]
    herramientas = [x for x in pasos if x["tipo"] == "herramienta"]
    if inf.get("incompleto") and not herramientas:
        return "no_uso_herramientas"
    if inf.get("incompleto"):
        return "informe_invalido"
    if any(x["tipo"] == "modelo" and x.get("forzado") for x in pasos):
        return "limite_de_pasos"
    reportadas = [(c["tipo"], cta["cuenta"], c["monto"]) for cta in inf["cuentas"] for c in cta["causas"]]
    esperadas = [(e["causa"], e["cuenta"], e["monto"]) for e in t["esperado"] if e["causa"] != "residuo"]
    for tipo, cuenta, monto in esperadas:
        if any(r[0] == tipo and r[1] == cuenta and abs(r[2] - monto) <= 1 for r in reportadas):
            continue
        if any(r[1] == cuenta and abs(r[2] - monto) <= 1 for r in reportadas):
            return "tipo_equivocado"
        if any(r[0] == tipo and r[1] == cuenta for r in reportadas):
            return "monto_equivocado"
        return "no_encontro"
    if p.get("falsos_culpables"):
        return "falso_culpable"
    return "residuo_incorrecto"


def _ultima_carpeta() -> Path | None:
    carpetas = sorted(CARPETA.glob("evals_*"))
    return carpetas[-1] if carpetas else None


def analizar(carpeta: str | Path | None = None) -> str:
    carpeta = Path(carpeta) if carpeta else _ultima_carpeta()
    if not carpeta or not carpeta.exists():
        raise SystemExit("No hay trazas de evals. Corré primero: python -m conciliacion evals")
    trazas = [json.loads(r.read_text(encoding="utf-8")) for r in sorted(carpeta.glob("*.json"))]
    if not trazas:
        raise SystemExit(f"La carpeta {carpeta} no tiene trazas.")

    por_categoria = defaultdict(list)
    uso = Counter()
    consulto_manual = rechazos = 0
    for t in trazas:
        cat = _clasificar(t)
        if cat:
            por_categoria[cat].append(t)
        nombres = [x["nombre"] for x in t["pasos"] if x["tipo"] == "herramienta"]
        uso.update(nombres)
        consulto_manual += "buscar_manual" in nombres
        rechazos += sum(1 for x in t["pasos"] if x["tipo"] == "entrega" and x["es_error"])

    modelo = trazas[0]["modelo"]
    aciertos = sum(1 for t in trazas if t["puntaje"].get("acierto"))
    lineas = [
        f"# Análisis de errores — {modelo}",
        f"_Corrida: `{carpeta.name}` · generado {datetime.now():%Y-%m-%d %H:%M}_", "",
        f"**{aciertos} de {len(trazas)} corridas acertaron.** "
        f"Consultó el manual en {consulto_manual} de {len(trazas)}. "
        f"La validación rechazó {rechazos} informes (que el modelo tuvo que corregir).", "",
        "## Fallas por tipo (primer punto donde se rompe)", "",
        "| Tipo de falla | Corridas | Escenarios | Qué mirar |", "|---|---|---|---|",
    ]
    for clave, (nombre, accion) in CATEGORIAS.items():
        casos = por_categoria.get(clave, [])
        if casos:
            escs = ", ".join(sorted({c["escenario"] for c in casos}, key=lambda e: int(e[1:])))
            lineas.append(f"| {nombre} | {len(casos)} | {escs} | {accion} |")
    if not por_categoria:
        lineas.append("| Sin fallas | 0 | — | — |")

    lineas += ["", "## Uso de herramientas", "", "| Herramienta | Llamadas |", "|---|---|"]
    lineas += [f"| {n} | {c} |" for n, c in uso.most_common()]

    lineas += ["", "## Detalle de cada falla", ""]
    for clave, (nombre, _) in CATEGORIAS.items():
        for t in por_categoria.get(clave, []):
            inf = t["informe"]
            reportado = "; ".join(f"{c['tipo']} {cta['cuenta']} {c['monto']:,.0f}"
                                  for cta in inf["cuentas"] for c in cta["causas"]) or "ninguna causa"
            esperado = "; ".join(f"{e['causa']} {e['cuenta']} {e['monto']:,.0f}" for e in t["esperado"])
            secuencia = " → ".join(x["nombre"] for x in t["pasos"] if x["tipo"] in ("herramienta", "entrega"))
            lineas += [f"### {t['escenario']} — {nombre}",
                       f"- Esperado: {esperado}", f"- Informó: {reportado}",
                       f"- Pasos: {inf['pasos']} · {inf['latencia_s']}s", f"- Secuencia: {secuencia or '—'}", ""]

    lineas += ["## Cómo usar este análisis",
               "1. Elegir la categoría con más corridas.",
               "2. Abrir esas trazas en el visor (`python -m conciliacion visor`) y leer el razonamiento.",
               "3. Cambiar UNA cosa (prompt, descripción de una herramienta o modelo).",
               "4. Volver a correr solo esos escenarios y comparar. Anotar el cambio y el resultado en el README."]

    salida = RAIZ / "evals" / f"analisis_{carpeta.name}.md"
    salida.write_text("\n".join(lineas), encoding="utf-8")
    return str(salida)
