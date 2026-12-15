"""Capa de evaluación: corre los escenarios en modo workflow e híbrido y compara.

Criterio de acierto por escenario (estricto):
- cada causa esperada aparece con el mismo tipo, en la misma cuenta y con el mismo monto (±1 peso);
- no hay causas de más (falsos culpables);
- el residuo de cada cuenta coincide con el esperado.
"""
import statistics
from collections import defaultdict
from datetime import datetime

import json

from . import agente, deterministico, escenarios, trazas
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


def _una_corrida(esc: str, modo: str, llm, verbose: bool, id_corrida: str) -> dict:
    escenarios.cargar(esc)  # datos limpios en cada corrida (incluye ajustes)
    with conectar_admin() as adm:
        esp = esperados(adm, esc)
    with conectar_agente() as conn:
        difs = deterministico.diferencias(conn, 1)
        workflow = deterministico.informe_workflow(conn, 1)
    if modo == "workflow":
        p = puntuar(workflow, esp)
        return {**p, "pasos": 0, "costo": 0.0, "latencia": workflow.latencia_s, "error": None,
                "tokens_entrada": 0, "tokens_salida": 0}
    pasos_traza = []
    informe = agente.investigar(1, llm, verbose=verbose, traza=pasos_traza)
    p = puntuar(informe, esp)
    trazas.guardar(trazas.armar(
        esc, escenarios.DESCRIPCIONES[esc], f"{llm.nombre}/{llm.modelo}", difs,
        pasos_traza, informe, workflow, esp, p, origen="evals"), subcarpeta=id_corrida)
    return {**p, "pasos": informe.pasos, "costo": informe.costo_usd, "latencia": informe.latencia_s,
            "error": None, "tokens_entrada": informe.tokens_entrada, "tokens_salida": informe.tokens_salida}


def _resumir(esc: str, modo: str, corridas: list[dict]) -> dict:
    validas = [c for c in corridas if c["error"] is None] or [
        {"pasos": 0, "costo": 0, "latencia": 0, "tokens_entrada": 0, "tokens_salida": 0}]
    return {
        "escenario": esc, "descripcion": escenarios.DESCRIPCIONES[esc], "modo": modo,
        "aciertos": sum(bool(c.get("acierto")) for c in corridas), "corridas": len(corridas),
        "errores": sum(c["error"] is not None for c in corridas),
        "falsos_culpables": max(c.get("falsos_culpables", 0) for c in corridas),
        "pasos": statistics.mean(c["pasos"] for c in validas),
        "costo_usd": statistics.mean(c["costo"] for c in validas),
        "latencia_s": statistics.mean(c["latencia"] for c in validas),
        # Créditos consumidos: con un modelo local el costo en USD es 0, pero los tokens miden el uso igual.
        "tokens_entrada": statistics.mean(c.get("tokens_entrada", 0) for c in validas),
        "tokens_salida": statistics.mean(c.get("tokens_salida", 0) for c in validas),
    }


def correr(modos=("workflow", "hibrido"), escenarios_a_correr=None, repeticiones=None,
           llm=None, verbose=False, al_terminar_escenario=None) -> list[dict]:
    """Corre las evals. Pensado para correr solo durante horas:
    - si una corrida falla (Ollama caído, timeout), se anota como error y se sigue;
    - al terminar cada escenario se llama a `al_terminar_escenario(filas)` para guardar el avance;
    - muestra el progreso y una estimación del tiempo restante."""
    import time
    import traceback

    escenarios_a_correr = escenarios_a_correr or escenarios.ESCENARIOS
    repeticiones = repeticiones or CONFIG.evals_repeticiones
    id_corrida = f"evals_{datetime.now():%Y%m%d-%H%M}"
    plan = [(e, m, 1 if m == "workflow" else repeticiones) for e in escenarios_a_correr for m in modos]
    total = sum(r for _, m, r in plan if m == "hibrido") or 1
    hechas, inicio, filas, gastado = 0, time.perf_counter(), [], 0.0
    for esc, modo, reps in plan:
        corridas = []
        for i in range(reps):
            # Guardrail: presupuesto total de la corrida de evals (importa con modelos pagos)
            if gastado >= CONFIG.max_usd_evals:
                print(f"⛔ Presupuesto de evals agotado (USD {gastado:.2f} ≥ {CONFIG.max_usd_evals}). "
                      "Se cortan las corridas restantes. Subí MAX_USD_EVALS en .env si corresponde.")
                if corridas:
                    filas.append(_resumir(esc, modo, corridas))
                return filas
            try:
                c = _una_corrida(esc, modo, llm, verbose, id_corrida)
            except Exception as e:  # una corrida rota no tira abajo la noche entera
                c = {"acierto": False, "falsos_culpables": 0, "pasos": 0, "costo": 0, "latencia": 0,
                     "tokens_entrada": 0, "tokens_salida": 0, "error": f"{type(e).__name__}: {e}"}
                if verbose:
                    traceback.print_exc()
            corridas.append(c)
            gastado += c.get("costo") or 0
            if modo == "hibrido":
                hechas += 1
                transcurrido = time.perf_counter() - inicio
                resta = transcurrido / hechas * (total - hechas)
                estado = "ERROR " + c["error"][:80] if c["error"] else ("acierto" if c["acierto"] else "falla")
                print(f"[{hechas}/{total}] {esc} #{i + 1}: {estado} · {c['latencia']:.0f}s · "
                      f"faltan ~{resta / 60:.0f} min", flush=True)
        filas.append(_resumir(esc, modo, corridas))
        if al_terminar_escenario:
            al_terminar_escenario(filas)
    return filas


def tabla_markdown(filas: list[dict], titulo: str = "") -> str:
    lineas = [f"# Resultados de evals{(' — ' + titulo) if titulo else ''}",
              f"_Generado: {datetime.now():%Y-%m-%d %H:%M}_", "",
              "Tiempo, validaciones, costo y créditos consumidos, por escenario (promedio de las corridas).", "",
              "| Esc. | Descripción | Modo | Aciertos | Falsos culpables | Errores | ¿Usó el modelo? | Pasos "
              "| Tokens entrada | Tokens salida | Costo USD | Latencia s |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for f in filas:
        tin, tout = f.get("tokens_entrada", 0), f.get("tokens_salida", 0)
        uso = "sí" if (tin or tout or f["pasos"]) else "no"
        lineas.append(
            f"| {f['escenario']} | {f['descripcion']} | {f['modo']} | {f['aciertos']}/{f['corridas']} | "
            f"{f['falsos_culpables']} | {f.get('errores', 0)} | {uso} | {f['pasos']:.1f} | {tin:,.0f} | {tout:,.0f} | "
            f"{f['costo_usd']:.4f} | {f['latencia_s']:.1f} |")
    lineas += ["", "## Totales por modo", "",
               "| Modo | Escenarios resueltos (todas las corridas) | Tokens totales | Costo total USD | Tiempo total s |",
               "|---|---|---|---|---|"]
    for modo in sorted({f["modo"] for f in filas}):
        del_modo = [f for f in filas if f["modo"] == modo]
        resueltos = sum(f["aciertos"] == f["corridas"] for f in del_modo)
        costo = sum(f["costo_usd"] * f["corridas"] for f in del_modo)
        tokens = sum((f.get("tokens_entrada", 0) + f.get("tokens_salida", 0)) * f["corridas"] for f in del_modo)
        tiempo = sum(f["latencia_s"] * f["corridas"] for f in del_modo)
        lineas.append(f"| {modo} | {resueltos}/{len(del_modo)} | {tokens:,.0f} | {costo:.4f} | {tiempo:,.0f} |")
    lineas += ["", f"_Límite: {len({f['escenario'] for f in filas})} escenarios sirven para encontrar patrones de falla, "
               "no para afirmar un porcentaje de precisión._"]
    return "\n".join(lineas)


def guardar(filas: list[dict], titulo: str = "") -> str:
    """Guarda la tabla en Markdown (para el README) y en JSON (para el visor).
    Cada modelo tiene su archivo, así se pueden comparar."""
    carpeta = RAIZ / "evals"
    nombre = "resultados" if titulo in ("", "solo workflow") else \
        "resultados_" + titulo.replace("/", "_").replace(":", "-")
    (carpeta / f"{nombre}.md").write_text(tabla_markdown(filas, titulo), encoding="utf-8")
    (carpeta / f"{nombre}.json").write_text(json.dumps(
        {"titulo": titulo, "fecha": datetime.now().isoformat(timespec="seconds"), "filas": filas},
        ensure_ascii=False, indent=1), encoding="utf-8")
    return str(carpeta / f"{nombre}.md")
