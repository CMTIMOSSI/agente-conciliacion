"""Línea de comandos.

  python -m conciliacion esquema                 crea el esquema y el rol del agente
  python -m conciliacion datos                   genera y verifica los 11 escenarios
  python -m conciliacion cargar E6               carga un escenario
  python -m conciliacion conciliar               informe en modo "solo workflow"
  python -m conciliacion investigar [-v]         informe del agente (modo híbrido)
  python -m conciliacion ajustes                 lista los borradores de ajuste
  python -m conciliacion ajustes --aprobar AJ-1-001 --usuario cinthya
  python -m conciliacion evals [--modos workflow] [--escenarios E5 E7] [--repeticiones 1]
"""
import argparse
import json
import sys

from . import escenarios
from .config import CONFIG


def _imprimir_informe(informe) -> None:
    print(json.dumps(informe.model_dump(), indent=2, ensure_ascii=False))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m conciliacion")
    sub = p.add_subparsers(dest="comando", required=True)
    sub.add_parser("esquema")
    sub.add_parser("datos")
    c = sub.add_parser("cargar")
    c.add_argument("escenario", choices=escenarios.ESCENARIOS)
    sub.add_parser("conciliar")
    inv = sub.add_parser("investigar")
    inv.add_argument("--proveedor", choices=["anthropic", "ollama"])
    inv.add_argument("--modelo")
    inv.add_argument("-v", "--verbose", action="store_true")
    aj = sub.add_parser("ajustes")
    aj.add_argument("--aprobar")
    aj.add_argument("--rechazar")
    aj.add_argument("--usuario", default="responsable")
    ev = sub.add_parser("evals")
    ev.add_argument("--modos", nargs="+", default=["workflow", "hibrido"], choices=["workflow", "hibrido"])
    ev.add_argument("--escenarios", nargs="+", choices=escenarios.ESCENARIOS)
    ev.add_argument("--repeticiones", type=int)
    ev.add_argument("--proveedor", choices=["anthropic", "ollama", "falso"])
    ev.add_argument("--modelo")
    ev.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args(argv)

    if a.comando == "esquema":
        from .db import crear_esquema
        crear_esquema()
        print("Esquema 'conciliacion' y rol 'agente_conciliacion' creados.")

    elif a.comando == "datos":
        from .db import conectar_admin
        from .deterministico import diferencias
        errores = 0
        for esc in escenarios.ESCENARIOS:
            libro = escenarios.cargar(esc)
            esperado = {}
            for e in libro.esperados:
                esperado[e["cuenta"]] = esperado.get(e["cuenta"], 0) + e["monto"]
            with conectar_admin() as conn:
                conn.execute("SET search_path TO conciliacion")
                real = {d["cuenta"]: d["diferencia"] for d in diferencias(conn, escenarios.CIERRE_ID)}
            ok = all(abs(real[k] - esperado.get(k, 0)) < 0.01 for k in real)
            errores += not ok
            print(f"{esc:<4} {'OK ' if ok else 'MAL'} {escenarios.DESCRIPCIONES[esc]:<55} diferencias {real}")
        print("Queda cargado E11. Usá 'cargar' para elegir otro.")
        return 1 if errores else 0

    elif a.comando == "cargar":
        escenarios.cargar(a.escenario)
        print(f"Cargado {a.escenario}: {escenarios.DESCRIPCIONES[a.escenario]}")

    elif a.comando == "conciliar":
        from .db import conectar_agente
        from .deterministico import informe_workflow
        with conectar_agente() as conn:
            _imprimir_informe(informe_workflow(conn, escenarios.CIERRE_ID))

    elif a.comando == "investigar":
        from .agente import investigar
        from .llm import crear_llm
        llm = crear_llm(a.proveedor, a.modelo)
        print(f"Investigando con {llm.nombre}/{llm.modelo}...")
        _imprimir_informe(investigar(escenarios.CIERRE_ID, llm, verbose=a.verbose))

    elif a.comando == "ajustes":
        from .db import conectar_admin
        with conectar_admin() as conn:
            conn.execute("SET search_path TO conciliacion")
            codigo, estado = (a.aprobar, "aprobado") if a.aprobar else (a.rechazar, "rechazado")
            if codigo:
                n = conn.execute(
                    """UPDATE ajustes_propuestos SET estado = %s, resuelto_por = %s, resuelto_en = now()
                       WHERE codigo = %s AND estado = 'borrador'""", (estado, a.usuario, codigo)).rowcount
                conn.commit()
                print(f"{codigo}: {estado}" if n else f"{codigo}: no existe o ya estaba resuelto")
                print("Nota: aprobar no contabiliza. El asiento lo registra Contabilidad.")
            for r in conn.execute("SELECT * FROM ajustes_propuestos ORDER BY id"):
                print(f"{r['codigo']} [{r['estado']}] {r['causa']}: D {r['cuenta_debe']} / "
                      f"H {r['cuenta_haber']} {float(r['importe']):,.2f} — {r['evidencia']}")

    elif a.comando == "evals":
        from . import evals
        llm = None
        if "hibrido" in a.modos:
            if a.proveedor == "falso":
                from .llm_falso import LLMImitaWorkflow
                llm = LLMImitaWorkflow()
            else:
                from .llm import crear_llm
                llm = crear_llm(a.proveedor, a.modelo)
        filas = evals.correr(a.modos, a.escenarios, a.repeticiones, llm, a.verbose)
        titulo = f"{llm.nombre}/{llm.modelo}" if llm else "solo workflow"
        print(evals.tabla_markdown(filas, titulo))
        print(f"\nGuardado en {evals.guardar(filas, titulo)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
