"""Capa de evaluación: corre los escenarios en modo workflow e híbrido y compara.

Criterio de acierto por escenario (estricto):
- cada causa esperada aparece con el mismo tipo, en la misma cuenta y con el mismo monto (±1 peso);
- no hay causas de más (falsos culpables);
- el residuo de cada cuenta coincide con el esperado.
"""
import statistics
from collections import defaultdict
from datetime import datetime

from . import agente, deterministico, escenarios
from .config import CONFIG, RAIZ
from .db import conectar_admin, conectar_agente

TOLERANCIA = 1.0


def esperados(conn, escenario: str) -> list[dict]:
    return [{**r, "monto": float(r["monto"])} for r in conn.execute(
        "SELECT causa, cuenta, monto FROM conciliacion.escenarios_esperados WHERE escenario_id = %s",
        (escenario,)).fetchall()]


def puntuar(informe, esperado: list[dict]) -> dict:
    """Compara el informe con la respuesta esperada."""
    causas_esp = [e for e in esperado if e["causa"] != "residuo"]
    residuo_esp = defaultdict(float)
    for e in esperado:
        if e["causa"] == "residuo":
            residuo_esp[e["cuenta"]] += e["monto"]

    reportadas = [(c.tipo, cta.cuenta, c.monto) for cta in informe.cuentas for c in cta.causas]
    pendientes = list(reportadas)
    encontradas = 0
    for e in causas_esp:
        match = next((r for r in pendientes if r[0] == e["causa"] and r[1] == e["cuenta"]
                      and abs(r[2] - e["monto"]) <= TOLERANCIA), None)
        if match:
            pendientes.remove(match)
            encontradas += 1
    falsos = len(pendientes)
    residuo_ok = all(abs(cta.residuo_no_explicado - residuo_esp.get(cta.cuenta, 0)) <= TOLERANCIA
                     for cta in informe.cuentas)
    acierto = encontradas == len(causas_esp) and falsos == 0 and residuo_ok and not informe.incompleto
    return {"acierto": acierto, "encontradas": encontradas, "esperadas": len(causas_esp),
            "falsos_culpables": falsos, "residuo_ok": residuo_ok}


def correr(modos=("workflow", "hibrido"), escenarios_a_correr=None, repeticiones=None,
           llm=None, verbose=False) -> list[dict]:
    escenarios_a_correr = escenarios_a_correr or escenarios.ESCENARIOS
    repeticiones = repeticiones or CONFIG.evals_repeticiones
    filas = []
    for esc in escenarios_a_correr:
        for modo in modos:
            reps = 1 if modo == "workflow" else repeticiones  # el workflow es determinístico
            corridas = []
            for i in range(reps):
                escenarios.cargar(esc)  # datos limpios en cada corrida (incluye ajustes)
                with conectar_admin() as adm:
                    esp = esperados(adm, esc)
                if modo == "workflow":
                    with conectar_agente() as conn:
                        informe = deterministico.informe_workflow(conn, 1)
                else:
                    informe = agente.investigar(1, llm, verbose=verbose)
                p = puntuar(informe, esp)
                corridas.append({**p, "pasos": informe.pasos, "costo": informe.costo_usd,
                                 "latencia": informe.latencia_s})
                if verbose:
                    print(f"{esc} {modo} #{i + 1}: {'OK' if p['acierto'] else 'FALLA'} {p}")
            filas.append({
                "escenario": esc, "descripcion": escenarios.DESCRIPCIONES[esc], "modo": modo,
                "aciertos": sum(c["acierto"] for c in corridas), "corridas": reps,
                "falsos_culpables": max(c["falsos_culpables"] for c in corridas),
                "pasos": statistics.mean(c["pasos"] for c in corridas),
                "costo_usd": statistics.mean(c["costo"] for c in corridas),
                "latencia_s": statistics.mean(c["latencia"] for c in corridas),
            })
    return filas


def tabla_markdown(filas: list[dict], titulo: str = "") -> str:
    lineas = [f"# Resultados de evals{(' — ' + titulo) if titulo else ''}",
              f"_Generado: {datetime.now():%Y-%m-%d %H:%M}_", "",
              "| Esc. | Descripción | Modo | Aciertos | Falsos culpables | Pasos | Costo USD | Latencia s |",
              "|---|---|---|---|---|---|---|---|"]
    for f in filas:
        lineas.append(
            f"| {f['escenario']} | {f['descripcion']} | {f['modo']} | {f['aciertos']}/{f['corridas']} | "
            f"{f['falsos_culpables']} | {f['pasos']:.1f} | {f['costo_usd']:.4f} | {f['latencia_s']:.1f} |")
    lineas += ["", "## Totales por modo", "", "| Modo | Escenarios resueltos (todas las corridas) | Costo total USD |",
               "|---|---|---|"]
    for modo in sorted({f["modo"] for f in filas}):
        del_modo = [f for f in filas if f["modo"] == modo]
        resueltos = sum(f["aciertos"] == f["corridas"] for f in del_modo)
        costo = sum(f["costo_usd"] * f["corridas"] for f in del_modo)
        lineas.append(f"| {modo} | {resueltos}/{len(del_modo)} | {costo:.4f} |")
    lineas += ["", "_Límite: 11 escenarios sirven para encontrar patrones de falla, "
               "no para afirmar un porcentaje de precisión._"]
    return "\n".join(lineas)


def guardar(filas: list[dict], titulo: str = "") -> str:
    ruta = RAIZ / "evals" / "resultados.md"
    ruta.write_text(tabla_markdown(filas, titulo), encoding="utf-8")
    return str(ruta)
