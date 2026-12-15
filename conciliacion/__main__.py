"""Línea de comandos.

  python -m conciliacion esquema                 crea el esquema y el rol del agente
  python -m conciliacion datos                   genera y verifica todos los escenarios
  python -m conciliacion cargar E6               carga un escenario
  python -m conciliacion conciliar               informe en modo "solo workflow"
  python -m conciliacion investigar [-v]         informe del agente (modo híbrido)
  python -m conciliacion ajustes                 lista los borradores de ajuste
  python -m conciliacion ajustes --aprobar AJ-1-001 --usuario cinthya
  python -m conciliacion evals [--modos workflow] [--escenarios E5 E7] [--repeticiones 1]
  python -m conciliacion verificar               chequea base, Ollama, modelo y manual antes de correr
  python -m conciliacion demo E11                el agente investiga un escenario, paso a paso
  python -m conciliacion analizar [carpeta]      análisis de errores de la última corrida de evals
  python -m conciliacion visor                   genera docs/demo/index.html con las trazas
"""
import argparse
import json
import sys

from . import escenarios
from .config import CONFIG


def _imprimir_informe(informe) -> None:
    print(json.dumps(informe.model_dump(), indent=2, ensure_ascii=False))


def main(argv=None) -> int:
    try:  # emojis y tildes en la consola de Windows aunque se redirija la salida
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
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
    de = sub.add_parser("demo")
    de.add_argument("escenario", choices=escenarios.ESCENARIOS)
    de.add_argument("--proveedor", choices=["anthropic", "ollama"])
    de.add_argument("--modelo")
    sub.add_parser("visor")
    sub.add_parser("verificar")
    an = sub.add_parser("analizar")
    an.add_argument("carpeta", nargs="?")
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
        print(f"Queda cargado {escenarios.ESCENARIOS[-1]}. Usá 'cargar' para elegir otro.")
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

    elif a.comando == "demo":
        _demo(a.escenario, a.proveedor, a.modelo)

    elif a.comando == "verificar":
        from .verificar import verificar
        return 0 if verificar() else 1

    elif a.comando == "analizar":
        from .analisis import analizar
        print(f"Análisis guardado en {analizar(a.carpeta)}")

    elif a.comando == "visor":
        from .visor import generar
        print(f"Visor generado: {generar()}")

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
        titulo = f"{llm.nombre}/{llm.modelo}" if llm else "solo workflow"
        filas = evals.correr(a.modos, a.escenarios, a.repeticiones, llm, a.verbose,
                             al_terminar_escenario=lambda f: evals.guardar(f, titulo))  # guarda el avance
        print(evals.tabla_markdown(filas, titulo))
        print(f"\nGuardado en {evals.guardar(filas, titulo)}")
        if llm:
            from .analisis import analizar
            from .visor import generar
            print(f"Análisis de errores: {analizar()}")
            print(f"Visor: {generar()}")
    return 0


def _demo(escenario: str, proveedor: str | None, modelo: str | None) -> None:
    """Demo narrada: datos → workflow → agente → informe → comparación con lo esperado."""
    from . import agente, deterministico, evals, trazas
    from .db import conectar_admin, conectar_agente
    from .llm import crear_llm
    from .visor import generar

    llm = crear_llm(proveedor, modelo)
    escenarios.cargar(escenario)
    print(f"\n═══ {escenario}: {escenarios.DESCRIPCIONES[escenario]} ═══")
    with conectar_agente() as conn:
        difs = deterministico.diferencias(conn, escenarios.CIERRE_ID)
        workflow = deterministico.informe_workflow(conn, escenarios.CIERRE_ID)
    print("\n1) Conciliación (SQL): mayor − core por cuenta")
    for d in difs:
        print(f"   {d['cuenta']} {d['nombre']:<42} {d['diferencia']:>14,.2f}")
    print("\n2) Chequeos conocidos C1–C5 (SQL, sin IA)")
    for c in workflow.cuentas:
        print(f"   {c.cuenta}: explican {sum(x.monto for x in c.causas):,.2f} — sin explicar {c.residuo_no_explicado:,.2f}")
    if not workflow.cuentas:
        print("   Sin diferencias: no hace falta el agente.")
    print(f"\n3) Agente ({llm.nombre}/{llm.modelo}) investigando…")
    pasos = []
    informe = agente.investigar(escenarios.CIERRE_ID, llm, traza=pasos)
    for p in pasos:
        print(trazas.narrar(p))
    print("\n4) Informe del agente")
    for c in informe.cuentas:
        print(f"   Cuenta {c.cuenta} — diferencia {c.diferencia:,.2f}")
        for causa in c.causas:
            print(f"     • {causa.tipo}: {causa.monto:,.2f} — {causa.descripcion}")
            print(f"       evidencia: {', '.join(causa.evidencia)}")
        print(f"     • residuo no explicado: {c.residuo_no_explicado:,.2f}")
    print(f"   Ajustes en borrador: {', '.join(informe.ajustes_propuestos) or 'ninguno'}")
    print(f"   Tiempo {informe.latencia_s}s · pasos {informe.pasos} · tokens {informe.tokens_entrada:,} de entrada "
          f"y {informe.tokens_salida:,} de salida · USD {informe.costo_usd}"
          f"{' · corte: ' + informe.corte if informe.corte else ''}")
    with conectar_admin() as adm:
        esp = evals.esperados(adm, escenario)
    puntaje = evals.puntuar(informe, esp)
    print(f"\n5) Contra la respuesta esperada: {'✅ ACIERTO' if puntaje['acierto'] else '❌ FALLA'} {puntaje}")
    ruta = trazas.guardar(trazas.armar(escenario, escenarios.DESCRIPCIONES[escenario],
                                       f"{llm.nombre}/{llm.modelo}", difs, pasos, informe, workflow,
                                       esp, puntaje, origen="demo"))
    print(f"\nTraza: {ruta}\nVisor: {generar()}")


def _ejecutar() -> int:
    """Errores esperables con un mensaje claro, sin traceback."""
    try:
        return main()
    except KeyboardInterrupt:
        print("\nInterrumpido.")
        return 130
    except Exception as e:
        import psycopg
        if isinstance(e, psycopg.OperationalError):
            print(f"No se pudo conectar a Postgres: {e}\n→ ¿Docker Desktop abierto y el contenedor levantado "
                  "(docker compose up -d en rag-local)? ¿DB_HOST, DB_PORT y DB_PASSWORD bien en .env?")
            return 2
        if isinstance(e, ModuleNotFoundError):
            print(f"Falta una librería: {e}\n→ Activá el entorno (.venv) y corré: pip install -r requirements.txt")
            return 2
        raise


if __name__ == "__main__":
    sys.exit(_ejecutar())
