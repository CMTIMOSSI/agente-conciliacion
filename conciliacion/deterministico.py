"""Capa 1: conciliación determinística.

Lo que tiene regla fija va en SQL: diferencias por cuenta y chequeos conocidos C1-C4.
Es más barato, exacto y auditable que un LLM. El modo "solo workflow" de las evals es esto.
"""
import time
from collections import defaultdict

from .modelos import Causa, InformeCierre, InformeCuenta

# Regla de inventario (manual, página 2): estado de la cuota -> cuenta contable
CUENTA_POR_ESTADO = {"vigente": "1311", "vencida": "1312"}


def _cierre(conn, cierre_id: int) -> dict:
    cierre = conn.execute("SELECT * FROM cierres WHERE id = %s", (cierre_id,)).fetchone()
    if not cierre:
        raise ValueError(f"No existe el cierre {cierre_id}")
    return cierre


def diferencias(conn, cierre_id: int) -> list[dict]:
    """Diferencia por cuenta conciliable: saldo del mayor - saldo del core."""
    cierre = _cierre(conn, cierre_id)
    filas = conn.execute(
        """
        WITH mayor AS (
            SELECT cuenta, SUM(debe - haber) AS saldo
            FROM asientos_mayor
            WHERE fecha_contable <= %(fecha)s
            GROUP BY cuenta
        ),
        core AS (
            SELECT CASE estado WHEN 'vigente' THEN '1311' WHEN 'vencida' THEN '1312' END AS cuenta,
                   SUM(capital) AS saldo
            FROM cuotas
            WHERE estado IN ('vigente', 'vencida')
            GROUP BY 1
        )
        SELECT c.cuenta, c.nombre,
               COALESCE(m.saldo, 0) AS saldo_mayor,
               COALESCE(k.saldo, 0) AS saldo_core,
               COALESCE(m.saldo, 0) - COALESCE(k.saldo, 0) AS diferencia
        FROM cuentas c
        LEFT JOIN mayor m ON m.cuenta = c.cuenta
        LEFT JOIN core  k ON k.cuenta = c.cuenta
        WHERE c.conciliable
        ORDER BY c.cuenta
        """,
        {"fecha": cierre["fecha"]},
    ).fetchall()
    return [{k: (float(v) if k.startswith(("saldo", "diferencia")) else v) for k, v in f.items()}
            for f in filas]


def _cuentas_conciliables(conn) -> set[str]:
    return {r["cuenta"] for r in conn.execute("SELECT cuenta FROM cuentas WHERE conciliable")}


def c1_cambios_estado_en_cierre(conn, cierre_id: int) -> list[dict]:
    """C1: cambios de estado entre la hora de corte del mayor y la foto del core."""
    cierre = _cierre(conn, cierre_id)
    filas = conn.execute(
        """
        SELECT h.entidad_id AS cuota_id, h.estado_anterior, h.estado_nuevo, h.fecha_hora,
               c.capital, o.referencia_operacion
        FROM historial_estados h
        JOIN cuotas c ON c.id = h.entidad_id
        LEFT JOIN operaciones_core o
               ON o.entidad = 'cuota' AND o.entidad_id = h.entidad_id AND o.fecha_hora = h.fecha_hora
        WHERE h.entidad = 'cuota'
          AND h.fecha_hora > %(corte)s AND h.fecha_hora <= %(foto)s
        ORDER BY h.fecha_hora
        """,
        {"corte": cierre["hora_corte_mayor"], "foto": cierre["hora_foto_core"]},
    ).fetchall()
    hallazgos = []
    for f in filas:
        efecto = defaultdict(float)
        # El mayor todavía refleja el estado anterior; el core, el nuevo.
        if f["estado_anterior"] in CUENTA_POR_ESTADO:
            efecto[CUENTA_POR_ESTADO[f["estado_anterior"]]] += float(f["capital"])
        if f["estado_nuevo"] in CUENTA_POR_ESTADO:
            efecto[CUENTA_POR_ESTADO[f["estado_nuevo"]]] -= float(f["capital"])
        hallazgos.append({
            "chequeo": "C1", "tipo": "cambio_estado_cierre",
            "descripcion": (f"Cuota {f['cuota_id']} pasó de {f['estado_anterior']} a "
                            f"{f['estado_nuevo']} a las {f['fecha_hora']:%H:%M}, después del corte del mayor"),
            "evidencia": [x for x in (f["referencia_operacion"], f"cuota {f['cuota_id']}") if x],
            "efecto": dict(efecto),
        })
    return hallazgos


def c2_duplicados_sin_reversa(conn, cierre_id: int) -> list[dict]:
    """C2: misma referencia con más de un asiento automático y sin reversa."""
    cierre = _cierre(conn, cierre_id)
    conciliables = _cuentas_conciliables(conn)
    refs = conn.execute(
        """
        SELECT referencia_operacion, ARRAY_AGG(DISTINCT nro_asiento ORDER BY nro_asiento) AS nros
        FROM asientos_mayor a
        WHERE origen = 'automatico' AND referencia_operacion IS NOT NULL
          AND fecha_contable <= %(fecha)s
          AND NOT EXISTS (SELECT 1 FROM asientos_mayor r
                          WHERE r.origen = 'reversa'
                            AND r.referencia_operacion = a.referencia_operacion)
        GROUP BY referencia_operacion
        HAVING COUNT(DISTINCT nro_asiento) > 1
        """,
        {"fecha": cierre["fecha"]},
    ).fetchall()
    hallazgos = []
    for r in refs:
        sobrantes = r["nros"][1:]
        lineas = conn.execute(
            "SELECT cuenta, debe, haber FROM asientos_mayor WHERE nro_asiento = ANY(%s)",
            (sobrantes,)).fetchall()
        efecto = defaultdict(float)
        for l in lineas:
            if l["cuenta"] in conciliables:
                efecto[l["cuenta"]] += float(l["debe"] - l["haber"])
        hallazgos.append({
            "chequeo": "C2", "tipo": "duplicado_sin_reversar",
            "descripcion": f"La referencia {r['referencia_operacion']} tiene {len(r['nros'])} asientos automáticos y ninguna reversa",
            "evidencia": [r["referencia_operacion"]] + [f"asiento {n}" for n in r["nros"]],
            "efecto": dict(efecto),
        })
    return hallazgos


def c3_operaciones_sin_asiento(conn, cierre_id: int) -> list[dict]:
    """C3: operaciones del core sin ningún asiento con su referencia.

    Decisión de diseño: verifica que el asiento EXISTA, en cualquier fecha. No controla que
    la fecha contable sea la correcta. Ese hueco es el que deja pasar la causa no prevista (E11).
    """
    cierre = _cierre(conn, cierre_id)
    conciliables = _cuentas_conciliables(conn)
    ops = conn.execute(
        """
        SELECT o.*,
               COALESCE((SELECT h.estado_nuevo FROM historial_estados h
                         WHERE h.entidad = o.entidad AND h.entidad_id = o.entidad_id
                           AND h.fecha_hora = o.fecha_hora LIMIT 1), 'vigente') AS estado_resultante
        FROM operaciones_core o
        WHERE o.fecha_hora <= %(foto)s
          AND NOT EXISTS (SELECT 1 FROM asientos_mayor a
                          WHERE a.referencia_operacion = o.referencia_operacion)
        ORDER BY o.fecha_hora
        """,
        {"foto": cierre["hora_foto_core"]},
    ).fetchall()
    estado_param = {"DESEMBOLSO": "vigente", "PASE_VENCIDO": "vigente",
                    "COBRO_VIGENTE": "vigente", "COBRO_VENCIDO": "vencida"}
    hallazgos = []
    for o in ops:
        estado = estado_param.get(o["tipo_evento"], o["estado_resultante"])
        param = conn.execute(
            """SELECT cuenta_debe, cuenta_haber FROM parametria_contable
               WHERE tipo_evento = %s AND estado = %s""", (o["tipo_evento"], estado)).fetchone()
        efecto = defaultdict(float)
        if param:
            importe = float(o["importe"])
            # Falta el asiento: el mayor no tiene ese debe ni ese haber.
            if param["cuenta_debe"] in conciliables:
                efecto[param["cuenta_debe"]] -= importe
            if param["cuenta_haber"] in conciliables:
                efecto[param["cuenta_haber"]] += importe
        hallazgos.append({
            "chequeo": "C3", "tipo": "no_contabilizada",
            "descripcion": (f"Operación {o['referencia_operacion']} ({o['tipo_evento']}, "
                            f"{float(o['importe']):,.0f}) del {o['fecha_hora']:%d/%m %H:%M} sin asiento"),
            "evidencia": [o["referencia_operacion"]],
            "efecto": dict(efecto),
        })
    return hallazgos


def c4_manuales_sin_correlato(conn, cierre_id: int) -> list[dict]:
    """C4: asientos manuales sin referencia o con una referencia que no existe en el core."""
    cierre = _cierre(conn, cierre_id)
    conciliables = _cuentas_conciliables(conn)
    filas = conn.execute(
        """
        SELECT nro_asiento, MIN(usuario) AS usuario, MIN(fecha_contable) AS fecha,
               MIN(referencia_operacion) AS referencia,
               ARRAY_AGG(cuenta) AS cuentas, ARRAY_AGG(debe - haber) AS netos
        FROM asientos_mayor a
        WHERE origen = 'manual' AND fecha_contable <= %(fecha)s
          AND (referencia_operacion IS NULL
               OR NOT EXISTS (SELECT 1 FROM operaciones_core o
                              WHERE o.referencia_operacion = a.referencia_operacion))
        GROUP BY nro_asiento
        """,
        {"fecha": cierre["fecha"]},
    ).fetchall()
    hallazgos = []
    for f in filas:
        efecto = defaultdict(float)
        for cuenta, neto in zip(f["cuentas"], f["netos"]):
            if cuenta in conciliables:
                efecto[cuenta] += float(neto)
        hallazgos.append({
            "chequeo": "C4", "tipo": "asiento_manual_sin_correlato",
            "descripcion": (f"Asiento manual {f['nro_asiento']} del {f['fecha']:%d/%m} de "
                            f"{f['usuario']}, referencia {f['referencia'] or 'vacía'}. Derivar a revisión."),
            "evidencia": [f"asiento {f['nro_asiento']}", f"usuario {f['usuario']}"],
            "efecto": dict(efecto),
        })
    return hallazgos


CHEQUEOS = [c1_cambios_estado_en_cierre, c2_duplicados_sin_reversa,
            c3_operaciones_sin_asiento, c4_manuales_sin_correlato]


def correr_chequeos(conn, cierre_id: int) -> list[dict]:
    return [h for chequeo in CHEQUEOS for h in chequeo(conn, cierre_id)]


def informe_workflow(conn, cierre_id: int) -> InformeCierre:
    """Modo 'solo workflow': explica con los chequeos y deja el resto como residuo."""
    inicio = time.perf_counter()
    difs = diferencias(conn, cierre_id)
    hallazgos = correr_chequeos(conn, cierre_id)
    cuentas = []
    for d in difs:
        if abs(d["diferencia"]) < 0.01:
            continue
        causas = [
            Causa(tipo=h["tipo"], monto=round(h["efecto"][d["cuenta"]], 2),
                  evidencia=h["evidencia"], descripcion=h["descripcion"])
            for h in hallazgos if abs(h["efecto"].get(d["cuenta"], 0)) >= 0.01
        ]
        explicado = sum(c.monto for c in causas)
        cuentas.append(InformeCuenta(
            cuenta=d["cuenta"], diferencia=d["diferencia"], causas=causas,
            residuo_no_explicado=round(d["diferencia"] - explicado, 2)))
    return InformeCierre(
        cierre_id=cierre_id, modo="workflow", cuentas=cuentas,
        resumen="Sin diferencias." if not cuentas else "Explicado con los chequeos C1-C4.",
        latencia_s=round(time.perf_counter() - inicio, 3))
