"""Genera trazas de ejemplo GUIONADAS para el visor (origen = "ejemplo").

Las herramientas se ejecutan de verdad contra la base; las decisiones las toma un guion
que imita una buena investigación. Sirven para ver el visor antes de tener corridas reales.
El visor las marca como ejemplo. Se reemplazan con: python -m conciliacion demo E11

Uso: python scripts/trazas_de_ejemplo.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from conciliacion import agente, deterministico, escenarios, evals, trazas  # noqa: E402
from conciliacion.db import conectar_admin, conectar_agente  # noqa: E402
from conciliacion.llm import Llamada, Respuesta  # noqa: E402
from conciliacion.llm_falso import LLMGuion  # noqa: E402


def paso(texto, nombre, **args):
    return Respuesta(texto=texto, llamadas=[Llamada(f"g{abs(hash((nombre, str(args)))) % 10**6}", nombre, args)])


GUIONES = {
    "E11": [
        paso("Arranco por las diferencias y los chequeos automáticos.", "obtener_diferencias", cierre_id=1),
        paso("La 1311 tiene −18.000 y ningún chequeo lo explica. Busco operaciones de noviembre por ese importe.",
             "buscar_operaciones_core", desde="2026-11-01", hasta="2026-11-30", importe=18000),
        paso("Hay un cobro y su reversa (OP-5063) sobre la misma cuota. Veo cómo se contabilizó la reversa.",
             "buscar_asientos", referencia="OP-5063"),
        paso("La reversa del 20/11 está contabilizada con fecha 02/12: fuera del período. Consulto la regla.",
             "buscar_manual", pregunta="fecha contable de la reversa de un cobro"),
        paso("El manual (p. 5) dice que la reversa va con la fecha de la operación y que requiere ajuste. Lo propongo.",
             "proponer_ajuste", causa="otra: reversa contabilizada en otro período", cuenta_debe="1311",
             cuenta_haber="1110", importe=18000,
             evidencia="OP-5063 (reversa 20/11) contabilizada el 02/12 en asiento 1063; manual p. 5"),
        Respuesta(texto="Toda la diferencia queda explicada.", llamadas=[Llamada("fin", "entregar_informe", {
            "resumen": "La diferencia de −18.000 en 1311 se debe a la reversa de un cobro registrada en noviembre "
                       "y contabilizada en diciembre. Se propone el ajuste en el período correcto.",
            "cuentas": [{"cuenta": "1311", "diferencia": -18000, "residuo_no_explicado": 0, "causas": [{
                "tipo": "otra", "monto": -18000,
                "evidencia": ["OP-5063", "asiento 1063 (fecha contable 2026-12-02)", "cuota 3153", "manual p. 5"],
                "descripcion": "Reversa del cobro de la cuota 3153 registrada en el core el 20/11 y contabilizada "
                               "el 02/12: el mayor de noviembre tiene el cobro pero no su reversa."}]}]})]),
    ],
    "E7": [
        paso("Arranco por las diferencias y los chequeos automáticos.", "obtener_diferencias", cierre_id=1),
        paso("C3 explica +35.000 en 1311 (OP-5066 sin asiento). Lo verifico.", "buscar_asientos", referencia="OP-5066"),
        paso("Confirmado: no hay asiento. Quedan −117.000 en 1311 y +117.000 en 1312, misma cifra con signo opuesto. "
             "Sin cambios de estado en el corte, sospecho de la imputación. Miro la parametría.",
             "obtener_parametria", producto="PERSONAL"),
        paso("La parametría acredita los cobros de vencidas en 1311. Verifico qué dice el manual.",
             "buscar_manual", pregunta="a qué cuenta se imputa el cobro de una cuota vencida"),
        paso("El manual (p. 4) dice 1312. Cuantifico todos los cobros de vencidas.",
             "buscar_operaciones_core", tipo_evento="COBRO_VENCIDO"),
        paso("Total 117.000: explica exacto las dos cuentas. Propongo la reclasificación.", "proponer_ajuste",
             causa="parametria_incorrecta", cuenta_debe="1311", cuenta_haber="1312", importe=117000,
             evidencia="parametria COBRO_VENCIDO acredita 1311; manual p. 4 indica 1312; 6 cobros de vencidas"),
        paso("Y el asiento faltante de OP-5066.", "proponer_ajuste", causa="no_contabilizada", cuenta_debe="1110",
             cuenta_haber="1311", importe=35000, evidencia="OP-5066 sin asiento; manual p. 8"),
        Respuesta(texto="Explicado.", llamadas=[Llamada("fin", "entregar_informe", {
            "resumen": "Dos causas combinadas: un cobro sin contabilizar y la parametría de cobros de vencidas mal "
                       "configurada. Se proponen dos ajustes y corregir la parametría.",
            "cuentas": [
                {"cuenta": "1311", "diferencia": -82000, "residuo_no_explicado": 0, "causas": [
                    {"tipo": "no_contabilizada", "monto": 35000, "evidencia": ["OP-5066", "manual p. 8"],
                     "descripcion": "Cobro de cuota vigente del 20/11 sin asiento en el mayor."},
                    {"tipo": "parametria_incorrecta", "monto": -117000,
                     "evidencia": ["parametria COBRO_VENCIDO", "manual p. 4", "6 operaciones COBRO_VENCIDO"],
                     "descripcion": "Los cobros de cuotas vencidas se acreditan en 1311; el manual indica 1312."}]},
                {"cuenta": "1312", "diferencia": 117000, "residuo_no_explicado": 0, "causas": [
                    {"tipo": "parametria_incorrecta", "monto": 117000,
                     "evidencia": ["parametria COBRO_VENCIDO", "manual p. 4"],
                     "descripcion": "Contrapartida: 1312 nunca recibió el haber de esos cobros."}]}]})]),
    ],
}


def main():
    for esc, guion in GUIONES.items():
        escenarios.cargar(esc)
        with conectar_agente() as conn:
            difs = deterministico.diferencias(conn, 1)
            workflow = deterministico.informe_workflow(conn, 1)
        pasos = []
        llm = LLMGuion(guion)
        llm.nombre, llm.modelo = "ejemplo", "guion"
        informe = agente.investigar(1, llm, traza=pasos)
        with conectar_admin() as adm:
            esp = evals.esperados(adm, esc)
        puntaje = evals.puntuar(informe, esp)
        ruta = trazas.guardar(trazas.armar(esc, escenarios.DESCRIPCIONES[esc], "ejemplo/guion", difs, pasos,
                                           informe, workflow, esp, puntaje, origen="ejemplo"), "ejemplos")
        print(esc, "acierto" if puntaje["acierto"] else f"FALLA {puntaje}", ruta.name)


if __name__ == "__main__":
    main()
