"""La evidencia del informe se verifica contra la base: no alcanza con citar algo."""
import re

import pytest

from conciliacion import agente, escenarios
from conciliacion.llm import Llamada, Respuesta
from conciliacion.llm_falso import LLMGuion, LLMImitaWorkflow
from conciliacion.modelos import Causa, InformeCuenta
from conciliacion.verificacion import verificar_informe


def _cuenta(cuenta, dif, causas, residuo=0.0):
    return InformeCuenta(cuenta=cuenta, diferencia=dif, residuo_no_explicado=residuo,
                         causas=[Causa(tipo=t, monto=m, evidencia=e, descripcion="descripción") for t, m, e in causas])


def test_caso_real_del_14_12_se_rechaza(conn_agente):
    """El informe que entregó qwen2.5:7b en E11: 'no contabilizada' citando asientos contabilizados."""
    escenarios.cargar("E11")
    evidencia_textual = ["Asiento 1025 (referencia OP-5025)", "Asiento 1039 (referencia OP-5039)",
                         "Asiento 1057 (referencia OP-5057)"]
    informe = [_cuenta("1311", -18000, [("no_contabilizada", -18000, evidencia_textual)])]
    errores = verificar_informe(conn_agente, 1, informe)
    assert errores and "sí tienen asiento" in errores[0]


def test_referencia_inventada(conn_agente):
    escenarios.cargar("E3")
    errores = verificar_informe(conn_agente, 1, [_cuenta("1311", 35000, [("no_contabilizada", 35000, ["OP-99999"])])])
    assert "no existen: OP-99999" in errores[0]


def test_duplicado_legitimo_no_pasa_como_duplicado(conn_agente):
    """E8: dos cobros del mismo importe con referencias distintas. No es duplicado."""
    escenarios.cargar("E8")
    refs = [r["referencia_operacion"] for r in conn_agente.execute(
        "SELECT referencia_operacion FROM operaciones_core WHERE importe = 30000 "
        "AND fecha_hora::date = '2026-11-18'").fetchall()]
    errores = verificar_informe(conn_agente, 1, [_cuenta("1311", 15000, [("duplicado_sin_reversar", 15000, refs)])])
    assert errores and "NO es duplicado" in errores[0]


def test_cambio_de_estado_sin_cambio_en_la_ventana(conn_agente):
    escenarios.cargar("E1")
    otra = conn_agente.execute("SELECT id FROM cuotas WHERE estado = 'vigente' LIMIT 1").fetchone()["id"]
    errores = verificar_informe(conn_agente, 1, [_cuenta("1311", 40000, [("cambio_estado_cierre", 40000,
                                                                          [f"cuota {otra}"])])])
    assert errores


@pytest.mark.parametrize("esc", ["E1", "E2", "E3", "E4", "E6", "E8"])
def test_la_evidencia_de_los_chequeos_sql_pasa(esc, conn_agente):
    """Lo que encuentran C1-C5 es evidencia verdadera: el verificador no puede rechazarlo."""
    escenarios.cargar(esc)
    informe = agente.investigar(1, LLMImitaWorkflow(), conn=conn_agente, solo_residuo=False)
    assert not informe.incompleto


def test_el_agente_corrige_o_deja_residuo(conn_agente):
    """Rechazado por evidencia falsa, el modelo entrega con residuo: es aceptado."""
    escenarios.cargar("E11")
    falso = Respuesta(llamadas=[Llamada("a", "entregar_informe", {"resumen": "x", "cuentas": [
        {"cuenta": "1311", "diferencia": -18000, "residuo_no_explicado": 0,
         "causas": [{"tipo": "no_contabilizada", "monto": -18000, "evidencia": ["OP-99999"], "descripcion": "x x x x"}]}]})])
    honesto = Respuesta(llamadas=[Llamada("b", "entregar_informe", {"resumen": "x", "cuentas": [
        {"cuenta": "1311", "diferencia": -18000, "residuo_no_explicado": -18000, "causas": []}]})])
    traza = []
    informe = agente.investigar(1, LLMGuion([falso, honesto]), conn=conn_agente, traza=traza, solo_residuo=False)
    assert not informe.incompleto and informe.cuentas[0].residuo_no_explicado == -18000
    assert [p["es_error"] for p in traza if p["tipo"] == "entrega"] == [True, False]


def test_iteracion2_parametria_que_coincide_con_el_manual_se_rechaza(conn_agente):
    """Informe real de qwen2.5:7b en E11 (iteración 2): 'parametria_incorrecta' citando una
    parametría que coincide con el manual. Antes pasaba porque el texto decía 'parametría' y 'manual'."""
    escenarios.cargar("E11")
    evidencia = ["Manual de imputación contable (Página 4): 'El cobro de una cuota vencida siempre se imputa "
                 "al haber de la cuenta 1312'", "Parametría del sistema: La parametría indica que el cobro de una "
                 "cuota vencida se imputa en la cuenta 1312, no en la cuenta 1311."]
    errores = verificar_informe(conn_agente, 1, [_cuenta("1311", -18000, [("parametria_incorrecta", -18000, evidencia)])])
    assert errores and "coincide con el manual" in errores[0]


def test_parametria_realmente_incorrecta_pasa(conn_agente):
    escenarios.cargar("E5")
    evidencia = ["Parametría de COBRO_VENCIDO acredita 1311", "Manual página 4: el haber es 1312"]
    assert not verificar_informe(conn_agente, 1, [_cuenta("1311", -1, [("parametria_incorrecta", -1, evidencia)])])


def test_parametria_incorrecta_sin_citar_el_evento(conn_agente):
    escenarios.cargar("E5")
    evidencia = ["Parametría del sistema mal configurada", "Manual página 4"]
    errores = verificar_informe(conn_agente, 1, [_cuenta("1311", -1, [("parametria_incorrecta", -1, evidencia)])])
    assert errores and "COBRO_VENCIDO" in errores[0]


def test_imputacion_unica_coincide_con_la_pagina_4_del_manual():
    """La tabla del código (reglas_manual) es la de la página 4 del manual."""
    from conciliacion.config import RAIZ
    from conciliacion.reglas_manual import IMPUTACION_MANUAL
    texto = next((RAIZ / "docs" / "manual").glob("*.md")).read_text(encoding="utf-8")
    pagina4 = texto.split("## Página 4")[1].split("## Página 5")[0]
    filas = {m[0]: (m[1], m[2]) for m in re.findall(r"\| (COBRO_VENCIDO|COBRO_VIGENTE|DESEMBOLSO|PASE_VENCIDO) \|[^|]*\| (\d{4}) \| \**(\d{4})\** \|", pagina4)}
    assert len(filas) == 4
    for (evento, _estado), cuentas in IMPUTACION_MANUAL.items():
        if evento in filas:
            assert filas[evento] == cuentas


def test_e12_otra_con_la_operacion_y_su_asiento_pasa(conn_agente):
    """La explicación correcta de E12 (operación y asiento por importes distintos) se acepta."""
    escenarios.cargar("E12")
    op = conn_agente.execute("""SELECT o.referencia_operacion, a.nro_asiento FROM operaciones_core o
        JOIN asientos_mayor a ON a.referencia_operacion = o.referencia_operacion AND a.haber > 0
        WHERE a.haber <> o.importe""").fetchone()
    informe = [_cuenta("1311", 2500, [("otra", 2500, [op["referencia_operacion"], f"asiento {op['nro_asiento']}"])])]
    assert verificar_informe(conn_agente, 1, informe) == []
