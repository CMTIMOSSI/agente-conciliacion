"""Etapa 2 y 4: mecánica del loop y guardrails, con un LLM guionado (sin modelo real)."""
from conciliacion import escenarios
from conciliacion.agente import investigar
from conciliacion.llm import Llamada, Respuesta
from conciliacion.llm_falso import LLMGuion, LLMImitaWorkflow


def _entregar(cuentas, id_="e1"):
    return Respuesta(llamadas=[Llamada(id_, "entregar_informe", {"cuentas": cuentas, "resumen": "x"})])


def test_sin_diferencia_no_llama_al_llm(conn_agente):
    escenarios.cargar("E9")
    llm = LLMGuion([Respuesta()])
    informe = investigar(1, llm, conn=conn_agente, solo_residuo=False)
    assert llm.llamadas_recibidas == []
    assert informe.cuentas == [] and informe.costo_usd == 0


def test_circuito_completo_imitando_workflow(conn_agente):
    escenarios.cargar("E6")
    informe = investigar(1, LLMImitaWorkflow(), conn=conn_agente, solo_residuo=False)
    assert not informe.incompleto
    assert informe.pasos == 1
    assert {c.cuenta for c in informe.cuentas} == {"1311", "1312"}


def _op_sin_asiento(conn):
    return conn.execute("""SELECT referencia_operacion FROM operaciones_core o WHERE NOT EXISTS
        (SELECT 1 FROM asientos_mayor a WHERE a.referencia_operacion = o.referencia_operacion)""").fetchone()[
        "referencia_operacion"]


def test_informe_que_no_cuadra_se_rechaza_y_se_corrige(conn_agente):
    escenarios.cargar("E3")
    ref = _op_sin_asiento(conn_agente)
    malo = _entregar([{"cuenta": "1311", "diferencia": 35000, "residuo_no_explicado": 0, "causas": [
        {"tipo": "no_contabilizada", "monto": 30000, "evidencia": [ref], "descripcion": "falta asiento"}]}])
    bueno = _entregar([{"cuenta": "1311", "diferencia": 35000, "residuo_no_explicado": 5000, "causas": [
        {"tipo": "no_contabilizada", "monto": 30000, "evidencia": [ref], "descripcion": "falta asiento"}]}], "e2")
    informe = investigar(1, LLMGuion([malo, bueno]), conn=conn_agente, solo_residuo=False)
    assert not informe.incompleto
    assert informe.cuentas[0].residuo_no_explicado == 5000


def test_causa_sin_evidencia_se_rechaza(conn_agente):
    escenarios.cargar("E3")
    sin_evidencia = _entregar([{"cuenta": "1311", "diferencia": 35000, "residuo_no_explicado": 0, "causas": [
        {"tipo": "no_contabilizada", "monto": 35000, "evidencia": [], "descripcion": "falta asiento"}]}])
    informe = investigar(1, LLMGuion([sin_evidencia]), conn=conn_agente, solo_residuo=False)
    assert informe.incompleto  # 3 rechazos → todo a residuo, nunca una explicación inventada
    assert informe.cuentas[0].residuo_no_explicado == 35000


def test_diferencia_falseada_se_rechaza(conn_agente):
    escenarios.cargar("E3")
    falseada = _entregar([{"cuenta": "1311", "diferencia": 30000, "residuo_no_explicado": 0, "causas": [
        {"tipo": "no_contabilizada", "monto": 30000, "evidencia": ["OP-1"], "descripcion": "falta asiento"}]}])
    assert investigar(1, LLMGuion([falseada]), conn=conn_agente, solo_residuo=False).incompleto


def test_limite_de_pasos_fuerza_la_entrega(conn_agente):
    escenarios.cargar("E3")
    buscar = Respuesta(llamadas=[Llamada("b", "buscar_asientos", {"cuenta": "1311"})])
    final = _entregar([{"cuenta": "1311", "diferencia": 35000, "residuo_no_explicado": 35000, "causas": []}])
    llm = LLMGuion([buscar, buscar, final])
    informe = investigar(1, llm, conn=conn_agente, max_pasos_por_diferencia=2, solo_residuo=False)
    assert informe.pasos == 2
    assert llm.llamadas_recibidas[-1] == {"herramientas": ["entregar_informe"], "forzar": "entregar_informe"}


def test_modelo_que_no_usa_herramientas_termina_incompleto(conn_agente):
    escenarios.cargar("E3")
    informe = investigar(1, LLMGuion([Respuesta(texto="Creo que es un duplicado.")]), conn=conn_agente, solo_residuo=False)
    assert informe.incompleto and informe.cuentas[0].causas == []


def test_compactar_recorta_resultados_viejos_y_conserva_el_primero_y_los_ultimos():
    from conciliacion.agente import RESULTADOS_COMPLETOS, compactar
    largo = "x" * 5000
    mensajes = [{"rol": "usuario", "texto": "pedido"}]
    for i in range(8):
        mensajes += [{"rol": "asistente", "texto": "", "llamadas": []},
                     {"rol": "resultados", "resultados": [{"id": str(i), "nombre": "n", "contenido": largo,
                                                           "es_error": False}]}]
    vista = compactar(mensajes)
    largos = [len(m["resultados"][0]["contenido"]) for m in vista if m["rol"] == "resultados"]
    assert largos[0] == 5000                                   # diferencias y hallazgos
    assert all(l < 1000 for l in largos[1:-RESULTADOS_COMPLETOS])  # viejos recortados
    assert all(l == 5000 for l in largos[-RESULTADOS_COMPLETOS:])  # recientes completos
    assert len(mensajes[4]["resultados"][0]["contenido"]) == 5000  # el historial original no se toca


def test_si_sql_explica_todo_no_llama_al_llm(conn_agente):
    """Iteración 6: E2 lo explica C2 por completo. El agente no se usa y el resultado es el del SQL."""
    escenarios.cargar("E2")
    llm = LLMGuion([Respuesta(texto="no debería llamarse")])
    informe = investigar(1, llm, conn=conn_agente)
    assert llm.llamadas_recibidas == []
    assert informe.modo == "hibrido" and informe.costo_usd == 0
    assert informe.cuentas[0].causas[0].tipo == "duplicado_sin_reversar"


def test_si_queda_residuo_si_llama_al_llm(conn_agente):
    """E7: C3 explica una parte, la parametría no. Queda residuo: el agente investiga."""
    escenarios.cargar("E7")
    llm = LLMImitaWorkflow()
    informe = investigar(1, llm, conn=conn_agente)
    assert informe.pasos == 1  # sí se lo llamó


def test_rechazo_por_formato_dice_que_campo_falta_en_espanol(conn_agente):
    """Iteración 7: el caso real de la iteración 5 (causa sin 'descripcion')."""
    from conciliacion.agente import _validar_entrega
    informe, error = _validar_entrega({"cuentas": [{"cuenta": "1311", "diferencia": -18000, "residuo_no_explicado": 0,
                                                    "causas": [{"tipo": "otra", "monto": -18000,
                                                                "evidencia": ["OP-5063"]}]}]},
                                      1, {"1311": -18000})
    assert informe is None
    assert "cuenta 1311, causa #1: falta el campo 'descripcion'" in error
    assert "oraciones" in error and "Field required" not in error


def test_rechazo_por_tipo_invalido_y_cuadre(conn_agente):
    from conciliacion.agente import _validar_entrega
    _, error = _validar_entrega({"cuentas": [{"cuenta": "1311", "diferencia": -18000, "residuo_no_explicado": 0,
                                              "causas": [{"tipo": "reversa", "monto": -18000, "evidencia": ["OP-5063"],
                                                          "descripcion": "una causa"}]}]}, 1, {"1311": -18000})
    assert "'reversa' no es válido" in error
    _, error = _validar_entrega({"cuentas": [{"cuenta": "1311", "diferencia": -18000, "residuo_no_explicado": 0,
                                              "causas": []}]}, 1, {"1311": -18000})
    assert "no suman la diferencia" in error
