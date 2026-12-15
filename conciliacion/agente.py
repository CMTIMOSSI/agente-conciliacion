"""Capa 2: el agente. Loop agéntico escrito a mano, sin framework.

    ┌──────────────┐  pide herramientas   ┌──────────────┐
    │     LLM      │ ───────────────────► │ herramientas │
    │  (decide)    │ ◄─────────────────── │ (ejecutan)   │
    └──────────────┘     resultados       └──────────────┘
           │ llama a entregar_informe
           ▼
    validación en código (Pydantic + cuadre + cuentas)
           │ ok                      │ error → vuelve al LLM para corregir
           ▼
       InformeCierre

El código, no el modelo, decide:
- si hay algo que investigar (sin diferencia, no se llama al LLM),
- cuándo se termina el presupuesto de pasos,
- si el informe es aceptable.
"""
import json
import time

from pydantic import ValidationError

from . import deterministico, herramientas
from .config import CONFIG
from .db import conectar_agente
from .llm import LLM
from .modelos import InformeCierre, InformeCuenta
from .prompts import SISTEMA, pedido_inicial
from .verificacion import verificar_informe

MAX_ENTREGAS_RECHAZADAS = 3
MAX_RESPUESTAS_SIN_HERRAMIENTA = 2
RESULTADOS_COMPLETOS = 4      # los últimos N resultados van completos
CHARS_RESULTADO_VIEJO = 600   # los anteriores, recortados


def _presupuesto_agotado(pasos: int, max_pasos: int, tokens: int, inicio: float, costo: float) -> str | None:
    """Los cuatro topes de una investigación. Devuelve el motivo del corte, o None."""
    if pasos >= max_pasos:
        return f"límite de pasos ({max_pasos})"
    if tokens >= CONFIG.max_tokens_por_investigacion:
        return f"límite de tokens ({CONFIG.max_tokens_por_investigacion:,})"
    if time.perf_counter() - inicio >= CONFIG.max_segundos_por_investigacion:
        return f"límite de tiempo ({CONFIG.max_segundos_por_investigacion} s)"
    if costo >= CONFIG.max_usd_por_investigacion:
        return f"límite de costo (USD {CONFIG.max_usd_por_investigacion})"
    return None


def compactar(mensajes: list[dict]) -> list[dict]:
    """Gestión de contexto: el modelo recibe TODO el historial en cada vuelta. Sin control,
    una investigación larga supera la ventana y Ollama corta el principio sin avisar
    (a veces, las instrucciones). Se recortan los resultados viejos; se conservan completos
    el primero (diferencias y hallazgos, que se usan hasta el final) y los últimos."""
    indices = [i for i, m in enumerate(mensajes) if m["rol"] == "resultados"]
    viejos = set(indices[1:-RESULTADOS_COMPLETOS]) if len(indices) > RESULTADOS_COMPLETOS + 1 else set()
    if not viejos:
        return mensajes
    salida = []
    for i, m in enumerate(mensajes):
        if i in viejos:
            m = {**m, "resultados": [
                {**r, "contenido": r["contenido"] if len(r["contenido"]) <= CHARS_RESULTADO_VIEJO else
                 r["contenido"][:CHARS_RESULTADO_VIEJO] + " ...[resultado anterior recortado; repetí la "
                 "consulta si lo necesitás completo]"} for r in m["resultados"]]}
        salida.append(m)
    return salida


CAMPOS_CAUSA = {
    "tipo": "uno de: cambio_estado_cierre, duplicado_sin_reversar, no_contabilizada, "
            "asiento_manual_sin_correlato, parametria_incorrecta, otra",
    "monto": "un número con signo: su aporte a la diferencia (mayor − core)",
    "evidencia": "una lista con al menos una referencia concreta, por ejemplo [\"OP-5063\", \"asiento 1063\"]",
    "descripcion": "una o dos oraciones que expliquen la causa",
}


def explicar_errores(error: ValidationError, cuenta: str) -> list[str]:
    """Iteración 7: traduce los errores de Pydantic a instrucciones cortas en español.
    En la iteración 5 el modelo omitió 'descripcion' tres veces seguidas: el error crudo
    (largo y en inglés) no le decía qué corregir."""
    mensajes = []
    for err in error.errors():
        loc = [str(x) for x in err["loc"]]
        campo = loc[-1] if loc else ""
        donde = f"cuenta {cuenta}"
        if len(loc) >= 2 and loc[0] == "causas":
            donde += f", causa #{int(loc[1]) + 1}"
        tipo = err["type"]
        if tipo == "missing":
            explicacion = CAMPOS_CAUSA.get(campo, "un valor")
            mensajes.append(f"{donde}: falta el campo '{campo}'. Tiene que ser {explicacion}.")
        elif tipo == "literal_error":
            mensajes.append(f"{donde}: el tipo {err.get('input')!r} no es válido. Usá {CAMPOS_CAUSA['tipo']}.")
        elif tipo in ("too_short", "string_too_short") and campo == "evidencia":
            mensajes.append(f"{donde}: la evidencia está vacía. Tiene que ser {CAMPOS_CAUSA['evidencia']}.")
        elif tipo in ("too_short", "string_too_short"):
            mensajes.append(f"{donde}: '{campo}' es demasiado corto. Tiene que ser {CAMPOS_CAUSA.get(campo, 'más largo')}.")
        elif tipo in ("float_parsing", "float_type", "int_parsing"):
            mensajes.append(f"{donde}: '{campo}' tiene que ser un número sin símbolos (vino {err.get('input')!r}).")
        elif tipo == "value_error":
            mensajes.append(f"{donde}: {str(err.get('ctx', {}).get('error', err['msg']))}")
        else:
            mensajes.append(f"{donde}: '{campo}' inválido ({err['msg']}).")
    return mensajes


def _validar_entrega(argumentos: dict, cierre_id: int, difs_reales: dict[str, float], conn=None):
    """Devuelve (informe, None) si es válido, o (None, mensaje de error para el modelo).
    Tres niveles: forma (Pydantic: tipos, cuadre), cuentas y diferencias reales, y evidencia
    verificada contra la base (verificacion.py)."""
    cuentas, errores_forma = [], []
    for i, c in enumerate(argumentos.get("cuentas") or []):
        try:
            cuentas.append(InformeCuenta(**c))
        except ValidationError as e:
            errores_forma += explicar_errores(e, c.get("cuenta", f"#{i + 1}") if isinstance(c, dict) else f"#{i + 1}")
        except TypeError:
            errores_forma.append(f"La cuenta #{i + 1} no es un objeto con cuenta, diferencia, causas y residuo_no_explicado.")
    if errores_forma:
        return None, ("Informe rechazado por formato. Corregí esto y volvé a llamar a entregar_informe con el "
                      "informe COMPLETO:\n- " + "\n- ".join(errores_forma))
    errores = []
    informadas = {c.cuenta for c in cuentas}
    faltan = set(difs_reales) - informadas
    sobran = informadas - set(difs_reales)
    if faltan:
        errores.append(f"Faltan cuentas con diferencia: {sorted(faltan)}")
    if sobran:
        errores.append(f"Sobran cuentas sin diferencia: {sorted(sobran)}")
    for c in cuentas:
        real = difs_reales.get(c.cuenta)
        if real is not None and abs(c.diferencia - real) > 0.01:
            errores.append(f"Cuenta {c.cuenta}: la diferencia real es {real:.2f}, no {c.diferencia:.2f}")
    if not errores and conn is not None:
        errores = verificar_informe(conn, cierre_id, cuentas)
    if errores:
        return None, "Informe rechazado: " + " | ".join(errores)
    return InformeCierre(cierre_id=cierre_id, modo="hibrido", cuentas=cuentas,
                         resumen=argumentos.get("resumen", "")), None


def investigar(cierre_id: int, llm: LLM, conn=None, verbose: bool = False,
               max_pasos_por_diferencia: int | None = None,
               traza: list | None = None, solo_residuo: bool = True) -> InformeCierre:
    """Investiga las diferencias del cierre. Si se pasa `traza` (una lista), se registra
    cada paso: qué decidió el modelo, qué devolvió cada herramienta y cuánto tardó.
    `solo_residuo=False` llama al modelo aunque SQL explique todo (lo usan los tests del loop)."""
    inicio = time.perf_counter()
    traza = traza if traza is not None else []
    propia = conn is None
    conn = conn or conectar_agente()
    try:
        difs = [d for d in deterministico.diferencias(conn, cierre_id) if abs(d["diferencia"]) >= 0.01]

        # Guardrail 1: sin diferencia no hay nada que investigar. No se gasta un token.
        if not difs:
            return InformeCierre(cierre_id=cierre_id, modo="hibrido", cuentas=[],
                                 resumen="Sin diferencias: no se llamó al agente.",
                                 latencia_s=round(time.perf_counter() - inicio, 3))

        # Iteración 6: si los chequeos SQL ya explican toda la diferencia, tampoco se llama al LLM.
        # El agente solo investiga lo que SQL deja sin explicar (decisión D1). Así el híbrido nunca
        # queda peor que el SQL solo en lo ya explicado: en la iteración 5, el modelo recibió la causa
        # resuelta por C5 y la clasificó mal.
        workflow = deterministico.informe_workflow(conn, cierre_id)
        if solo_residuo and all(abs(c.residuo_no_explicado) < 0.01 for c in workflow.cuentas):
            traza.append({"tipo": "recordatorio",
                          "texto": "Los chequeos SQL explican toda la diferencia: no se llamó al agente."})
            return workflow.model_copy(update={
                "modo": "hibrido", "latencia_s": round(time.perf_counter() - inicio, 3),
                "resumen": "Explicado por los chequeos SQL (C1-C5): no se llamó al agente."})

        difs_reales = {d["cuenta"]: d["diferencia"] for d in difs}
        max_pasos = (max_pasos_por_diferencia or CONFIG.max_pasos_por_diferencia) * len(difs)
        ctx = herramientas.Contexto(conn=conn, cierre_id=cierre_id,
                                    tope_importe=sum(abs(d) for d in difs_reales.values()))
        mensajes = [{"rol": "usuario", "texto": pedido_inicial(cierre_id, difs, max_pasos)}]
        entregar = [h for h in herramientas.DEFINICIONES if h["name"] == "entregar_informe"]

        pasos = rechazos = sin_herramienta = tokens_in = tokens_out = forzadas = 0
        informe, corte, consultas_hechas = None, None, {}

        while informe is None:
            # Guardrail 2: presupuesto agotado (pasos, tokens, tiempo o dinero) → solo puede entregar.
            motivo = _presupuesto_agotado(pasos, max_pasos, tokens_in + tokens_out, inicio,
                                          llm.costo_usd(tokens_in, tokens_out))
            agotado = motivo is not None
            if agotado:
                corte = corte or motivo
                forzadas += 1
                if forzadas > 2:  # ya se le pidió entregar dos veces: se corta sin más gasto
                    break
            t0 = time.perf_counter()
            resp = llm.responder(SISTEMA, compactar(mensajes),
                                 entregar if agotado else herramientas.DEFINICIONES,
                                 forzar="entregar_informe" if agotado else None)
            tokens_in += resp.tokens_entrada
            tokens_out += resp.tokens_salida
            traza.append({"tipo": "modelo", "texto": resp.texto, "forzado": agotado,
                          "pide": [l.nombre for l in resp.llamadas],
                          "tokens_entrada": resp.tokens_entrada, "tokens_salida": resp.tokens_salida,
                          "segundos": round(time.perf_counter() - t0, 2)})
            mensajes.append({"rol": "asistente", "texto": resp.texto, "llamadas": resp.llamadas})
            if verbose and resp.texto:
                print(f"  [modelo] {resp.texto[:300]}")

            if not resp.llamadas:
                sin_herramienta += 1
                if sin_herramienta > MAX_RESPUESTAS_SIN_HERRAMIENTA:
                    break
                mensajes.append({"rol": "usuario",
                                 "texto": "Entregá el resultado llamando a la herramienta entregar_informe."})
                traza.append({"tipo": "recordatorio", "texto": "El modelo respondió sin usar herramientas."})
                continue

            resultados = []
            for llamada in resp.llamadas:
                t0 = time.perf_counter()
                if llamada.nombre == "entregar_informe":
                    candidato, error = _validar_entrega(llamada.argumentos, cierre_id, difs_reales, conn)
                    if candidato:
                        informe = candidato
                        contenido, es_error = "Informe aceptado.", False
                    else:
                        # Guardrail 3: el código valida; el modelo corrige.
                        rechazos += 1
                        contenido, es_error = error, True
                elif agotado:
                    contenido, es_error = (f"Presupuesto agotado: {corte}. Entregá el informe con lo "
                                           "verificado y el resto como residuo no explicado."), True
                else:
                    pasos += 1
                    # Guardrail: un modelo en bucle repite la misma consulta. No se ejecuta de nuevo.
                    clave = (llamada.nombre, json.dumps(llamada.argumentos, sort_keys=True, default=str))
                    if clave in consultas_hechas and llamada.nombre != "proponer_ajuste":
                        contenido, es_error = ("Ya hiciste exactamente esta consulta (paso "
                                               f"{consultas_hechas[clave]}); el resultado no cambia. "
                                               "Probá otra consulta o entregá el informe."), True
                    else:
                        consultas_hechas[clave] = pasos
                        contenido, es_error = herramientas.ejecutar(ctx, llamada.nombre, llamada.argumentos)
                traza.append({"tipo": "entrega" if llamada.nombre == "entregar_informe" else "herramienta",
                              "paso": pasos, "nombre": llamada.nombre, "argumentos": llamada.argumentos,
                              "resultado": contenido, "es_error": es_error,
                              "segundos": round(time.perf_counter() - t0, 2)})
                if verbose:
                    print(f"  [{pasos:>2}] {llamada.nombre}({llamada.argumentos}) "
                          f"-> {'ERROR ' if es_error else ''}{contenido[:160]}")
                resultados.append({"id": llamada.id, "nombre": llamada.nombre,
                                   "contenido": contenido, "es_error": es_error})
            mensajes.append({"rol": "resultados", "resultados": resultados})

            if rechazos >= MAX_ENTREGAS_RECHAZADAS:
                break

        if informe is None:
            # Sin informe válido: todo queda como residuo. Nunca se inventa una explicación.
            informe = InformeCierre(
                cierre_id=cierre_id, modo="hibrido", incompleto=True,
                resumen="El agente no entregó un informe válido; toda la diferencia queda sin explicar.",
                cuentas=[InformeCuenta(cuenta=c, diferencia=d, residuo_no_explicado=d)
                         for c, d in difs_reales.items()])

        informe.ajustes_propuestos = ctx.ajustes
        informe.corte = corte
        informe.pasos = pasos
        informe.tokens_entrada, informe.tokens_salida = tokens_in, tokens_out
        informe.costo_usd = llm.costo_usd(tokens_in, tokens_out)
        informe.latencia_s = round(time.perf_counter() - inicio, 2)
        return informe
    finally:
        if propia:
            conn.close()
