"""Guardrails de gasto, tiempo y bucles: el agente no puede gastar sin límite."""
import dataclasses
import json

import psycopg
import pytest

from conciliacion import agente, escenarios, evals, herramientas
from conciliacion.llm import Llamada, Respuesta
from conciliacion.llm_falso import LLMGuion

BUSCAR = Respuesta(llamadas=[Llamada("b", "buscar_asientos", {"cuenta": "1311"})],
                   tokens_entrada=60000, tokens_salida=100)
FINAL = Respuesta(llamadas=[Llamada("f", "entregar_informe", {"resumen": "x", "cuentas": [
    {"cuenta": "1311", "diferencia": 35000, "residuo_no_explicado": 35000, "causas": []}]})])


def _config(monkeypatch, **cambios):
    monkeypatch.setattr(agente, "CONFIG", dataclasses.replace(agente.CONFIG, **cambios))


def test_tope_de_tokens_fuerza_la_entrega(conn_agente, monkeypatch):
    _config(monkeypatch, max_tokens_por_investigacion=100000)
    escenarios.cargar("E3")
    llm = LLMGuion([BUSCAR, Respuesta(llamadas=[Llamada("c", "historial_estados", {})], tokens_entrada=60000), FINAL])
    informe = agente.investigar(1, llm, conn=conn_agente, solo_residuo=False)
    assert informe.corte.startswith("límite de tokens")
    assert llm.llamadas_recibidas[-1]["forzar"] == "entregar_informe"


def test_tope_de_tiempo(conn_agente, monkeypatch):
    _config(monkeypatch, max_segundos_por_investigacion=0)
    escenarios.cargar("E3")
    informe = agente.investigar(1, LLMGuion([FINAL]), conn=conn_agente, solo_residuo=False)
    assert informe.corte.startswith("límite de tiempo") and informe.pasos == 0


def test_tope_de_costo(conn_agente, monkeypatch):
    _config(monkeypatch, max_usd_por_investigacion=0.001)
    escenarios.cargar("E3")
    llm = LLMGuion([BUSCAR, FINAL])
    llm.costo_usd = lambda tin, tout: tin / 1e6  # simula un modelo pago
    informe = agente.investigar(1, llm, conn=conn_agente, solo_residuo=False)
    assert informe.corte.startswith("límite de costo") and informe.pasos == 1


def test_si_no_entrega_ni_forzado_se_corta_sin_gastar_mas(conn_agente, monkeypatch):
    _config(monkeypatch, max_segundos_por_investigacion=0)
    escenarios.cargar("E3")
    llm = LLMGuion([Respuesta(texto="sigo pensando...")])
    informe = agente.investigar(1, llm, conn=conn_agente, solo_residuo=False)
    assert informe.incompleto and len(llm.llamadas_recibidas) <= 3


def test_consulta_repetida_no_se_ejecuta(conn_agente):
    escenarios.cargar("E3")
    traza = []
    agente.investigar(1, LLMGuion([BUSCAR, BUSCAR, FINAL]), conn=conn_agente, traza=traza, solo_residuo=False)
    consultas = [p for p in traza if p["tipo"] == "herramienta"]
    assert not consultas[0]["es_error"]
    assert consultas[1]["es_error"] and "Ya hiciste" in consultas[1]["resultado"]


@pytest.mark.parametrize("args,mensaje", [
    ({"importe": 999999}, "supera la diferencia"),
    ({"cuenta_debe": "1311"}, "misma"),
])
def test_limites_de_ajustes(conn_agente, args, mensaje):
    escenarios.cargar("E3")
    ctx = herramientas.Contexto(conn=conn_agente, cierre_id=1, tope_importe=35000)
    base = {"causa": "no_contabilizada", "cuenta_debe": "1110", "cuenta_haber": "1311",
            "importe": 35000, "evidencia": "OP-5066 sin asiento"}
    salida, error = herramientas.ejecutar(ctx, "proponer_ajuste", {**base, **args})
    assert error and mensaje in json.loads(salida)["error"]


def test_maximo_de_ajustes(conn_agente, monkeypatch):
    monkeypatch.setattr(herramientas, "CONFIG", dataclasses.replace(herramientas.CONFIG,
                                                                    max_ajustes_por_investigacion=1))
    escenarios.cargar("E3")
    ctx = herramientas.Contexto(conn=conn_agente, cierre_id=1, tope_importe=35000)
    a = {"causa": "x", "cuenta_debe": "1110", "cuenta_haber": "1311", "importe": 10, "evidencia": "evidencia ok"}
    assert not herramientas.ejecutar(ctx, "proponer_ajuste", a)[1]
    assert herramientas.ejecutar(ctx, "proponer_ajuste", a)[1]


def test_sql_del_agente_tiene_timeout(conn_agente):
    assert conn_agente.execute("SHOW statement_timeout").fetchone()["statement_timeout"] == "10s"


def test_la_base_rechaza_ajuste_con_misma_cuenta(conn_agente):
    escenarios.cargar("E3")
    with pytest.raises(psycopg.errors.CheckViolation):
        conn_agente.execute("INSERT INTO ajustes_propuestos (codigo, cierre_id, causa, cuenta_debe, cuenta_haber,"
                            " importe, evidencia) VALUES ('X', 1, 'x', '1311', '1311', 1, 'evidencia ok')")


def test_presupuesto_de_evals_corta_la_corrida(monkeypatch, tmp_path):
    from conciliacion import trazas
    monkeypatch.setattr(trazas, "CARPETA", tmp_path)
    monkeypatch.setattr(evals, "CONFIG", dataclasses.replace(evals.CONFIG, max_usd_evals=0.0001))
    llm = LLMGuion([BUSCAR, FINAL])
    llm.costo_usd = lambda tin, tout: 1.0
    filas = evals.correr(("hibrido",), ["E5", "E10"], 1, llm)
    assert [f["escenario"] for f in filas] == ["E5"]  # E10 no se corrió
