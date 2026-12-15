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
    "E12": [
        paso("Arranco por las diferencias y los chequeos automáticos.", "obtener_diferencias", cierre_id=1),
        paso("La 1311 tiene +2.500 y ningún chequeo lo explica: el mayor tiene 2.500 más que el core. "
             "Miro las operaciones del mes con sus asientos.",
             "buscar_operaciones_core", desde="2026-11-01", hasta="2026-11-30"),
        paso("OP-5059 cobró 25.000 de la cuota 3154, pero su asiento 1059 acreditó 22.500 en la 1311: "
             "faltan 2.500 de haber. Verifico el asiento completo.", "buscar_asientos", referencia="OP-5059"),
        paso("Confirmado: un solo asiento, misma fecha, por 22.500. Consulto el manual sobre el importe del asiento.",
             "buscar_manual", pregunta="importe del asiento de un cobro de cuota"),
        paso("El manual (p. 4) dice que el importe es el capital de la cuota. Propongo completar la diferencia.",
             "proponer_ajuste", causa="otra: asiento por importe menor al de la operación", cuenta_debe="1110",
             cuenta_haber="1311", importe=2500,
             evidencia="OP-5059 por 25.000; asiento 1059 por 22.500; manual p. 4"),
        Respuesta(texto="Toda la diferencia queda explicada.", llamadas=[Llamada("fin", "entregar_informe", {
            "resumen": "La diferencia de +2.500 en 1311 se debe a que el cobro OP-5059 (25.000) se contabilizó "
                       "por 22.500. Se propone un ajuste por los 2.500 faltantes.",
            "cuentas": [{"cuenta": "1311", "diferencia": 2500, "residuo_no_explicado": 0, "causas": [{
                "tipo": "otra", "monto": 2500,
                "evidencia": ["OP-5059", "asiento 1059", "cuota 3154", "manual p. 4"],
                "descripcion": "El cobro OP-5059 de la cuota 3154 fue de 25.000 en el core, pero el asiento 1059 "
                               "acreditó solo 22.500 en la 1311."}]}]})]),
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
        informe = agente.investigar(1, llm, traza=pasos)  # E7 y E12 tienen residuo: se llama al agente
        with conectar_admin() as adm:
            esp = evals.esperados(adm, esc)
        puntaje = evals.puntuar(informe, esp)
        ruta = trazas.guardar(trazas.armar(esc, escenarios.DESCRIPCIONES[esc], "ejemplo/guion", difs, pasos,
                                           informe, workflow, esp, puntaje, origen="ejemplo"), "ejemplos")
        print(esc, "acierto" if puntaje["acierto"] else f"FALLA {puntaje}", ruta.name)


if __name__ == "__main__":
    main()
