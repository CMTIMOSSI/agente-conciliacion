"""Verificación determinística de la evidencia del informe.

El modelo cita evidencia; este módulo comprueba en la base que exista y que respalde la causa.
Nació de la primera corrida real: el agente atribuyó −18.000 a "no contabilizada" citando
asientos que SÍ estaban contabilizados. La validación de forma lo aceptó; esta no.

No reemplaza al agente (no busca causas ni calcula montos): solo impide afirmar algo que
los datos contradicen. Ante la duda, la causa se rechaza y el modelo corrige o deja residuo.
"""
import re

RE_OPERACION = re.compile(r"\bOP-\d+\b", re.IGNORECASE)
RE_ASIENTO = re.compile(r"\basiento\s*(?:n[°ºo.]?\s*)?(\d+)", re.IGNORECASE)
RE_CUOTA = re.compile(r"\bcuota\s*(?:n[°ºo.]?\s*)?(\d+)", re.IGNORECASE)


# Imputación correcta según el manual, página 4: (evento, estado) -> (debe, haber).
IMPUTACION_MANUAL = {
    ("DESEMBOLSO", "vigente"): ("1311", "1110"),
    ("PASE_VENCIDO", "vigente"): ("1312", "1311"),
    ("COBRO_VIGENTE", "vigente"): ("1110", "1311"),
    ("COBRO_VENCIDO", "vencida"): ("1110", "1312"),
    ("REVERSA_COBRO", "vigente"): ("1311", "1110"),
    ("REVERSA_COBRO", "vencida"): ("1312", "1110"),
}


def _parametria_distinta_del_manual(conn) -> set[str]:
    """Eventos cuya parametría configurada no coincide con el manual.
    Nació de la iteración 2: el agente informó 'parametria_incorrecta' citando una parametría
    que coincidía con el manual, y la verificación solo miraba que el texto dijera 'parametría'."""
    filas = conn.execute("SELECT tipo_evento, estado, cuenta_debe, cuenta_haber FROM parametria_contable").fetchall()
    return {f["tipo_evento"] for f in filas
            if IMPUTACION_MANUAL.get((f["tipo_evento"], f["estado"])) not in (None, (f["cuenta_debe"], f["cuenta_haber"]))}


def _referencias(evidencia: list[str]) -> dict:
    texto = " ".join(evidencia)
    return {
        "operaciones": sorted({m.upper() for m in RE_OPERACION.findall(texto)}),
        "asientos": sorted({int(m) for m in RE_ASIENTO.findall(texto)}),
        "cuotas": sorted({int(m) for m in RE_CUOTA.findall(texto)}),
        "texto": texto.lower(),
    }


def _existentes(conn, cierre: dict, refs: dict) -> tuple[dict, list[str]]:
    """Devuelve los datos de lo citado y la lista de referencias que no existen."""
    faltan = []
    ops = {}
    for ref in refs["operaciones"]:
        op = conn.execute("SELECT * FROM operaciones_core WHERE upper(referencia_operacion) = %s",
                          (ref,)).fetchone()
        en_mayor = conn.execute(
            """SELECT COUNT(DISTINCT nro_asiento) FILTER (WHERE fecha_contable <= %(f)s) AS en_periodo,
                      COUNT(DISTINCT nro_asiento) FILTER (WHERE origen = 'automatico'
                                                          AND fecha_contable <= %(f)s) AS automaticos,
                      COUNT(*) FILTER (WHERE origen = 'reversa') AS reversas,
                      COUNT(*) AS total
               FROM asientos_mayor WHERE upper(referencia_operacion) = %(r)s""",
            {"f": cierre["fecha"], "r": ref}).fetchone()
        if not op and not en_mayor["total"]:
            faltan.append(ref)
        ops[ref] = {"op": op, **en_mayor}
    asientos = {}
    for nro in refs["asientos"]:
        a = conn.execute("SELECT MIN(origen) AS origen, MIN(fecha_contable) AS fecha FROM asientos_mayor "
                         "WHERE nro_asiento = %s HAVING COUNT(*) > 0", (nro,)).fetchone()
        if not a:
            faltan.append(f"asiento {nro}")
        asientos[nro] = a
    cuotas = {}
    for cid in refs["cuotas"]:
        c = conn.execute("SELECT id FROM cuotas WHERE id = %s", (cid,)).fetchone()
        if not c:
            faltan.append(f"cuota {cid}")
        cuotas[cid] = c
    return {"ops": ops, "asientos": asientos, "cuotas": cuotas}, faltan


def _coherente(conn, cierre: dict, tipo: str, refs: dict, datos: dict) -> str | None:
    """Regla por tipo de causa. Devuelve el motivo del rechazo, o None si es coherente."""
    ops, asientos, cuotas = datos["ops"], datos["asientos"], datos["cuotas"]
    if tipo == "no_contabilizada":
        sin_asiento = [r for r, d in ops.items() if d["op"] and d["en_periodo"] == 0]
        if not sin_asiento:
            con = [r for r, d in ops.items() if d["en_periodo"]]
            detalle = f" ({', '.join(con)} sí tienen asiento en el período)" if con else ""
            return ("una causa 'no_contabilizada' tiene que citar al menos una operación del core SIN asiento "
                    f"en el período{detalle}")
    elif tipo == "duplicado_sin_reversar":
        if not any(d["automaticos"] > 1 and d["reversas"] == 0 for d in ops.values()):
            return ("un 'duplicado_sin_reversar' tiene que citar una referencia con más de un asiento "
                    "automático y sin reversa. Mismo importe con referencias distintas NO es duplicado")
    elif tipo == "cambio_estado_cierre":
        ids = set(cuotas) | {d["op"]["entidad_id"] for d in ops.values() if d["op"] and d["op"]["entidad"] == "cuota"}
        hubo = ids and conn.execute(
            "SELECT 1 FROM historial_estados WHERE entidad = 'cuota' AND entidad_id = ANY(%s) "
            "AND fecha_hora > %s AND fecha_hora <= %s LIMIT 1",
            (list(ids), cierre["hora_corte_mayor"], cierre["hora_foto_core"])).fetchone()
        if not hubo:
            return ("un 'cambio_estado_cierre' tiene que citar una cuota (o su operación) que cambió de estado "
                    "entre la hora de corte del mayor y la foto del core")
    elif tipo == "asiento_manual_sin_correlato":
        if not any(a and a["origen"] == "manual" for a in asientos.values()):
            return "un 'asiento_manual_sin_correlato' tiene que citar un asiento de origen manual"
    elif tipo == "parametria_incorrecta":
        if "parametr" not in refs["texto"] or "manual" not in refs["texto"]:
            return ("una 'parametria_incorrecta' tiene que citar la parametría (evento) y la página del manual "
                    "con la que no coincide")
        distintas = _parametria_distinta_del_manual(conn)
        if not distintas:
            return ("la parametría configurada coincide con el manual (página 4) en todos los eventos: "
                    "no hay parametría incorrecta. Buscá otra causa")
        texto = refs["texto"]
        if not any(ev.lower() in texto or ev.lower().replace("_", " ") in texto for ev in distintas):
            return ("una 'parametria_incorrecta' tiene que citar el evento cuya parametría difiere del manual "
                    f"({', '.join(sorted(distintas))})")
    elif tipo == "otra":
        if not (ops or asientos or cuotas):
            return "una causa 'otra' tiene que citar al menos una operación, asiento o cuota concretos"
    return None


def verificar_informe(conn, cierre_id: int, cuentas) -> list[str]:
    """Lista de errores de evidencia del informe (vacía si todo está respaldado)."""
    cierre = conn.execute("SELECT * FROM cierres WHERE id = %s", (cierre_id,)).fetchone()
    errores = []
    for cta in cuentas:
        for causa in cta.causas:
            refs = _referencias(causa.evidencia)
            datos, faltan = _existentes(conn, cierre, refs)
            prefijo = f"Cuenta {cta.cuenta}, causa '{causa.tipo}' ({causa.monto:,.2f})"
            if faltan:
                errores.append(f"{prefijo}: cita referencias que no existen: {', '.join(faltan)}")
                continue
            motivo = _coherente(conn, cierre, causa.tipo, refs, datos)
            if motivo:
                errores.append(f"{prefijo}: {motivo}")
    if errores:
        errores.append("Corregí esas causas con evidencia verificada, o pasá su monto a residuo_no_explicado.")
    return errores
