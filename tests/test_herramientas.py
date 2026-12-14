"""Etapa 2: herramientas de solo lectura, con totales, y errores devueltos como texto."""
import json

from conciliacion import escenarios, herramientas
from conciliacion.manual import buscar_local


def _ctx(conn):
    return herramientas.Contexto(conn=conn, cierre_id=1)


def test_obtener_diferencias_trae_hallazgos(conn_agente):
    escenarios.cargar("E6")
    salida, error = herramientas.ejecutar(_ctx(conn_agente), "obtener_diferencias", {"cierre_id": 1})
    datos = json.loads(salida)
    assert not error
    assert {h["chequeo"] for h in datos["hallazgos_chequeos"]} == {"C1", "C2"}


def test_no_puede_consultar_otro_cierre(conn_agente):
    escenarios.cargar("E1")
    salida, _ = herramientas.ejecutar(_ctx(conn_agente), "obtener_diferencias", {"cierre_id": 99})
    assert "error" in json.loads(salida)


def test_buscar_asientos_devuelve_totales(conn_agente):
    escenarios.cargar("E11")
    salida, _ = herramientas.ejecutar(_ctx(conn_agente), "buscar_asientos",
                                      {"cuenta": "1311", "desde": "2026-12-01"})
    datos = json.loads(salida)
    assert datos["totales_por_cuenta"][0]["debe"] == 18000  # la reversa mal fechada


def test_operaciones_por_tipo(conn_agente):
    escenarios.cargar("E11")
    salida, _ = herramientas.ejecutar(_ctx(conn_agente), "buscar_operaciones_core",
                                      {"tipo_evento": "REVERSA_COBRO"})
    assert json.loads(salida)["total_operaciones"] == 1


def test_parametro_inventado_se_ignora_y_se_avisa(conn_agente):
    escenarios.cargar("E1")
    salida, error = herramientas.ejecutar(_ctx(conn_agente), "buscar_asientos",
                                          {"columna": "x", "cuenta": "1312"})
    datos = json.loads(salida)
    assert not error and "columna" in datos["avisos"][0]
    assert {t["cuenta"] for t in datos["totales_por_cuenta"]} == {"1312"}


def test_tipos_se_corrigen(conn_agente):
    escenarios.cargar("E11")
    salida, error = herramientas.ejecutar(_ctx(conn_agente), "buscar_asientos",
                                          {"importe": "18,000", "nro_asiento": "1063", "origen": None})
    assert not error and json.loads(salida)["total_lineas"] == 2  # debe y haber


def test_falta_parametro_obligatorio(conn_agente):
    escenarios.cargar("E1")
    salida, error = herramientas.ejecutar(_ctx(conn_agente), "proponer_ajuste", {"causa": "x"})
    assert error and "inválidos" in salida


def test_herramienta_inexistente(conn_agente):
    salida, error = herramientas.ejecutar(_ctx(conn_agente), "ejecutar_sql", {"sql": "DROP TABLE x"})
    assert error and "desconocida" in salida


def test_manual_local_cobro_vencido():
    paginas = [r["pagina"] for r in buscar_local("a qué cuenta va el cobro de una cuota vencida")]
    assert 4 in paginas


def test_manual_local_reversa_fecha_contable():
    paginas = [r["pagina"] for r in buscar_local("reversa fecha contable período")]
    assert paginas[0] == 5
