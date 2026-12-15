"""Herramientas del agente.

Reglas de diseño:
- Solo lectura y con parámetros. No hay SQL libre: el modelo elige filtros, no escribe consultas.
- Devuelven JSON con totales calculados en SQL, para que el modelo no sume a mano.
- Los errores se devuelven al modelo como texto, nunca como excepción: así puede corregir.
- La única escritura es proponer_ajuste, y el rol de base de datos solo permite esa.
"""
import json
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from . import deterministico
from .config import CONFIG
from .manual import buscar_manual

MAX_FILAS = 40

FECHA = {"type": "string", "description": "Fecha YYYY-MM-DD"}
FECHA_HORA = {"type": "string", "description": "Fecha YYYY-MM-DD o fecha y hora YYYY-MM-DD HH:MM"}

DEFINICIONES = [
    {
        "name": "obtener_diferencias",
        "description": ("Devuelve la diferencia por cuenta conciliable (saldo del mayor menos saldo del core) "
                        "y los hallazgos de los chequeos automáticos C1-C5, con su efecto estimado por cuenta. "
                        "Los hallazgos son pistas: verificalos antes de informarlos."),
        "input_schema": {"type": "object", "properties": {"cierre_id": {"type": "integer"}},
                         "required": ["cierre_id"]},
    },
    {
        "name": "buscar_asientos",
        "description": ("Busca líneas de asientos del mayor. Todos los filtros son opcionales y se combinan. "
                        "Devuelve hasta 40 líneas y los totales de debe y haber por cuenta de TODO lo que "
                        "coincide con el filtro. Las fechas filtran por fecha contable."),
        "input_schema": {"type": "object", "properties": {
            "cuenta": {"type": "string"},
            "desde": FECHA, "hasta": FECHA,
            "referencia": {"type": "string", "description": "Referencia de operación, ej. OP-5012"},
            "origen": {"type": "string", "enum": ["automatico", "manual", "reversa"]},
            "nro_asiento": {"type": "integer"},
            "importe": {"type": "number", "description": "Importe exacto en debe o haber"},
        }},
    },
    {
        "name": "buscar_operaciones_core",
        "description": ("Busca operaciones del core (desembolsos, pases a vencido, cobros, reversas). "
                        "Filtros opcionales. Devuelve hasta 40 operaciones y el total y la cantidad por "
                        "tipo de evento de TODO lo que coincide. Las fechas filtran por fecha y hora de la operación. "
                        "Cada operación incluye sus asientos del mayor (misma referencia, sin filtro de fecha), "
                        "uno por línea: 'asiento N | fecha contable | origen | D cuenta importe | H cuenta importe'."),
        "input_schema": {"type": "object", "properties": {
            "entidad_id": {"type": "integer", "description": "Id de cuota (o de préstamo para desembolsos)"},
            "referencia": {"type": "string"},
            "tipo_evento": {"type": "string",
                            "enum": ["DESEMBOLSO", "PASE_VENCIDO", "COBRO_VIGENTE", "COBRO_VENCIDO", "REVERSA_COBRO"]},
            "desde": FECHA_HORA, "hasta": FECHA_HORA,
            "importe": {"type": "number"},
        }},
    },
    {
        "name": "historial_estados",
        "description": "Cambios de estado de cuotas con fecha y hora. Filtros opcionales.",
        "input_schema": {"type": "object", "properties": {
            "entidad_id": {"type": "integer", "description": "Id de cuota"},
            "desde": FECHA_HORA, "hasta": FECHA_HORA,
        }},
    },
    {
        "name": "obtener_parametria",
        "description": ("Cuentas del debe y del haber que el SISTEMA tiene configuradas por evento. "
                        "Puede estar mal: la fuente de verdad es el manual."),
        "input_schema": {"type": "object", "properties": {
            "producto": {"type": "string", "default": "PERSONAL"},
            "tipo_evento": {"type": "string"},
        }},
    },
    {
        "name": "buscar_manual",
        "description": ("Busca en el Manual de imputación contable de préstamos (fuente de verdad) y devuelve "
                        "los fragmentos más relevantes con su página. Usalo para saber la imputación correcta, "
                        "las reglas de corte y fecha contable, y si una causa requiere ajuste."),
        "input_schema": {"type": "object", "properties": {"pregunta": {"type": "string"}},
                         "required": ["pregunta"]},
    },
    {
        "name": "proponer_ajuste",
        "description": ("Guarda un BORRADOR de asiento de ajuste para que una persona lo apruebe. "
                        "No contabiliza nada. Proponé ajustes solo cuando el manual indica que corresponde."),
        "input_schema": {"type": "object", "properties": {
            "causa": {"type": "string"},
            "cuenta_debe": {"type": "string"},
            "cuenta_haber": {"type": "string"},
            "importe": {"type": "number", "exclusiveMinimum": 0},
            "evidencia": {"type": "string", "description": "Referencias, asientos y página del manual que lo justifican"},
        }, "required": ["causa", "cuenta_debe", "cuenta_haber", "importe", "evidencia"]},
    },
    {
        "name": "entregar_informe",
        "description": ("Entrega el informe final. Una entrada por cada cuenta con diferencia. En cada cuenta, "
                        "la suma de los montos de las causas más el residuo no explicado debe ser igual a la "
                        "diferencia. Si no cuadra o falta evidencia, se rechaza y hay que corregir."),
        "input_schema": {"type": "object", "properties": {
            "cuentas": {"type": "array", "items": {"type": "object", "properties": {
                "cuenta": {"type": "string"},
                "diferencia": {"type": "number"},
                "causas": {"type": "array", "items": {"type": "object", "properties": {
                    "tipo": {"type": "string", "enum": [
                        "cambio_estado_cierre", "duplicado_sin_reversar", "no_contabilizada",
                        "asiento_manual_sin_correlato", "parametria_incorrecta", "otra"]},
                    "monto": {"type": "number", "description": "Aporte con signo a la diferencia (mayor - core)"},
                    "evidencia": {"type": "array", "items": {"type": "string"}},
                    "descripcion": {"type": "string"},
                }, "required": ["tipo", "monto", "evidencia", "descripcion"]}},
                "residuo_no_explicado": {"type": "number"},
            }, "required": ["cuenta", "diferencia", "causas", "residuo_no_explicado"]}},
            "resumen": {"type": "string", "description": "Dos o tres oraciones para el responsable contable"},
        }, "required": ["cuentas", "resumen"]},
    },
]

NOMBRES = {d["name"] for d in DEFINICIONES}


def _json(valor) -> str:
    def conv(o):
        if isinstance(o, Decimal):
            return float(o)
        if isinstance(o, (date, datetime)):
            return o.isoformat(sep=" ") if isinstance(o, datetime) else o.isoformat()
        raise TypeError(type(o))
    return json.dumps(valor, default=conv, ensure_ascii=False)


def _hasta_inclusivo(valor: str) -> str:
    """'2026-11-30' como hasta incluye todo el día."""
    return f"{valor} 23:59:59" if valor and len(valor) == 10 else valor


@dataclass
class Contexto:
    conn: object
    cierre_id: int
    ajustes: list = field(default_factory=list)
    tope_importe: float = float("inf")  # ningún ajuste puede superar la diferencia total


def obtener_diferencias(ctx: Contexto, cierre_id: int) -> dict:
    if cierre_id != ctx.cierre_id:
        return {"error": f"Solo podés consultar el cierre {ctx.cierre_id}"}
    cierre = ctx.conn.execute("SELECT * FROM cierres WHERE id = %s", (cierre_id,)).fetchone()
    return {
        "cierre": cierre,
        "diferencias": deterministico.diferencias(ctx.conn, cierre_id),
        "hallazgos_chequeos": deterministico.correr_chequeos(ctx.conn, cierre_id),
        "convencion": "diferencia = saldo mayor - saldo core; saldo = debe - haber",
    }


def buscar_asientos(ctx: Contexto, cuenta=None, desde=None, hasta=None, referencia=None,
                    origen=None, nro_asiento=None, importe=None) -> dict:
    condiciones, params = [], {}
    for col, val, op in (("cuenta", cuenta, "="), ("fecha_contable", desde, ">="),
                         ("fecha_contable", hasta, "<="), ("referencia_operacion", referencia, "="),
                         ("origen", origen, "="), ("nro_asiento", nro_asiento, "=")):
        if val is not None:
            clave = f"p{len(params)}"
            condiciones.append(f"{col} {op} %({clave})s")
            params[clave] = val
    if importe is not None:
        condiciones.append("(debe = %(imp)s OR haber = %(imp)s)")
        params["imp"] = importe
    where = " AND ".join(condiciones) or "TRUE"
    filas = ctx.conn.execute(
        f"""SELECT nro_asiento, referencia_operacion, cuenta, debe, haber, fecha_contable, origen, usuario
            FROM asientos_mayor WHERE {where} ORDER BY fecha_contable, nro_asiento LIMIT {MAX_FILAS}""",
        params).fetchall()
    totales = ctx.conn.execute(
        f"""SELECT cuenta, COUNT(*) AS lineas, SUM(debe) AS debe, SUM(haber) AS haber,
                   SUM(debe - haber) AS neto
            FROM asientos_mayor WHERE {where} GROUP BY cuenta ORDER BY cuenta""", params).fetchall()
    total_lineas = sum(t["lineas"] for t in totales)
    return {"lineas": filas, "totales_por_cuenta": totales,
            "mostradas": len(filas), "total_lineas": total_lineas}


def _fmt(n) -> str:
    n = float(n)
    return f"{n:.0f}" if n == int(n) else f"{n:.2f}"


def _agregar_asientos(ctx: Contexto, operaciones: list[dict]) -> None:
    """Trazabilidad operación → asiento: a cada operación se le agregan los asientos del mayor con
    su misma referencia, sin filtro de fecha. Solo datos, sin interpretación.
    Formato compacto, una línea por asiento: "asiento 1063 | 2026-12-02 | automatico | D 1311 18000 | H 1110 18000".
    Con objetos anidados, una búsqueda de un mes superaba el tope de tamaño y se recortaba (E12)."""
    refs = [o["referencia_operacion"] for o in operaciones if o["referencia_operacion"]]
    lineas = ctx.conn.execute(
        """SELECT referencia_operacion, nro_asiento, cuenta, debe, haber, fecha_contable, origen
           FROM asientos_mayor WHERE referencia_operacion = ANY(%s)
           ORDER BY fecha_contable, nro_asiento, debe DESC, cuenta""", (refs,)).fetchall() if refs else []
    por_ref: dict = {}
    for l in lineas:
        asientos = por_ref.setdefault(l["referencia_operacion"], {})
        partes = asientos.setdefault(l["nro_asiento"], [f"asiento {l['nro_asiento']}",
                                                        l["fecha_contable"].isoformat(), l["origen"]])
        if l["debe"]:
            partes.append(f"D {l['cuenta']} {_fmt(l['debe'])}")
        if l["haber"]:
            partes.append(f"H {l['cuenta']} {_fmt(l['haber'])}")
    for o in operaciones:
        o["asientos"] = [" | ".join(p) for p in por_ref.get(o["referencia_operacion"], {}).values()]
        o["importe"] = _fmt(o["importe"])
        o["fecha_hora"] = o["fecha_hora"].strftime("%Y-%m-%d %H:%M")


def buscar_operaciones_core(ctx: Contexto, entidad_id=None, referencia=None, tipo_evento=None,
                            desde=None, hasta=None, importe=None) -> dict:
    condiciones, params = [], {}
    for col, val, op in (("entidad_id", entidad_id, "="), ("referencia_operacion", referencia, "="),
                         ("tipo_evento", tipo_evento, "="), ("fecha_hora", desde, ">="),
                         ("fecha_hora", _hasta_inclusivo(hasta), "<="), ("importe", importe, "=")):
        if val is not None:
            clave = f"p{len(params)}"
            condiciones.append(f"{col} {op} %({clave})s")
            params[clave] = val
    where = " AND ".join(condiciones) or "TRUE"
    filas = ctx.conn.execute(
        f"""SELECT referencia_operacion, entidad, entidad_id, tipo_evento, importe, fecha_hora
            FROM operaciones_core WHERE {where} ORDER BY fecha_hora LIMIT {MAX_FILAS}""", params).fetchall()
    totales = ctx.conn.execute(
        f"""SELECT tipo_evento, COUNT(*) AS cantidad, SUM(importe) AS total
            FROM operaciones_core WHERE {where} GROUP BY tipo_evento ORDER BY tipo_evento""",
        params).fetchall()
    _agregar_asientos(ctx, filas)
    # Los totales van primero: si el recorte de tamaño corta el resultado, se pierden las filas, no los totales.
    return {"totales_por_evento": totales, "total_operaciones": sum(t["cantidad"] for t in totales),
            "mostradas": len(filas), "operaciones": filas}


def historial_estados(ctx: Contexto, entidad_id=None, desde=None, hasta=None) -> dict:
    condiciones, params = ["entidad = 'cuota'"], {}
    for col, val, op in (("entidad_id", entidad_id, "="), ("fecha_hora", desde, ">="),
                         ("fecha_hora", _hasta_inclusivo(hasta), "<=")):
        if val is not None:
            clave = f"p{len(params)}"
            condiciones.append(f"{col} {op} %({clave})s")
            params[clave] = val
    where = " AND ".join(condiciones)
    filas = ctx.conn.execute(
        f"""SELECT h.entidad_id AS cuota_id, h.estado_anterior, h.estado_nuevo, h.fecha_hora, c.capital
            FROM historial_estados h JOIN cuotas c ON c.id = h.entidad_id
            WHERE {where} ORDER BY h.fecha_hora LIMIT {MAX_FILAS}""", params).fetchall()
    total = ctx.conn.execute(f"SELECT COUNT(*) AS n FROM historial_estados h WHERE {where}",
                             params).fetchone()["n"]
    return {"cambios": filas, "mostrados": len(filas), "total_cambios": total}


def obtener_parametria(ctx: Contexto, producto="PERSONAL", tipo_evento=None) -> dict:
    filas = ctx.conn.execute(
        """SELECT * FROM parametria_contable
           WHERE producto = %s AND (%s::text IS NULL OR tipo_evento = %s)
           ORDER BY tipo_evento, estado""", (producto, tipo_evento, tipo_evento)).fetchall()
    return {"parametria": filas}


def buscar_en_manual(ctx: Contexto, pregunta: str) -> dict:
    return {"fragmentos": buscar_manual(pregunta)}


def proponer_ajuste(ctx: Contexto, causa, cuenta_debe, cuenta_haber, importe, evidencia) -> dict:
    # Guardrails del único punto de escritura: cantidad, importe y forma del asiento.
    if len(ctx.ajustes) >= CONFIG.max_ajustes_por_investigacion:
        return {"error": f"Máximo {CONFIG.max_ajustes_por_investigacion} ajustes por investigación."}
    if importe > ctx.tope_importe + 0.01:
        return {"error": f"El importe {importe:,.2f} supera la diferencia total investigada "
                         f"({ctx.tope_importe:,.2f}). Revisá el monto."}
    if cuenta_debe == cuenta_haber:
        return {"error": "La cuenta del debe y la del haber no pueden ser la misma."}
    n = ctx.conn.execute("SELECT COUNT(*) AS n FROM ajustes_propuestos").fetchone()["n"] + 1
    codigo = f"AJ-{ctx.cierre_id}-{n:03d}"
    ctx.conn.execute(
        """INSERT INTO ajustes_propuestos (codigo, cierre_id, causa, cuenta_debe, cuenta_haber, importe, evidencia)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (codigo, ctx.cierre_id, causa, cuenta_debe, cuenta_haber, importe, evidencia))
    ctx.ajustes.append(codigo)
    return {"codigo": codigo, "estado": "borrador",
            "nota": "Queda pendiente de aprobación humana. No se contabilizó nada."}


IMPLEMENTACIONES = {
    "obtener_diferencias": obtener_diferencias,
    "buscar_asientos": buscar_asientos,
    "buscar_operaciones_core": buscar_operaciones_core,
    "historial_estados": historial_estados,
    "obtener_parametria": obtener_parametria,
    "buscar_manual": buscar_en_manual,
    "proponer_ajuste": proponer_ajuste,
}


ESQUEMAS = {d["name"]: d["input_schema"].get("properties", {}) for d in DEFINICIONES}


def normalizar_argumentos(nombre: str, argumentos) -> tuple[dict, list[str]]:
    """Los modelos chicos mandan '1' en lugar de 1, '35,000' en lugar de 35000, nulls,
    o parámetros que no existen. Se corrige lo inofensivo y se avisa lo descartado."""
    if not isinstance(argumentos, dict):
        return {}, [f"argumentos no eran un objeto: {argumentos!r}"]
    props = ESQUEMAS.get(nombre, {})
    limpios, avisos = {}, []
    for clave, valor in argumentos.items():
        if clave not in props:
            avisos.append(f"parámetro '{clave}' no existe y se ignoró")
            continue
        if valor is None or valor == "":
            continue
        tipo = props[clave].get("type")
        try:
            if tipo == "integer" and not isinstance(valor, int):
                valor = int(float(str(valor).replace(",", "")))
            elif tipo == "number" and not isinstance(valor, (int, float)):
                valor = float(str(valor).replace(",", ""))
            elif tipo == "string" and not isinstance(valor, str):
                valor = str(valor)
        except ValueError:
            avisos.append(f"'{clave}' debía ser {tipo} y vino {valor!r}")
            continue
        limpios[clave] = valor
    return limpios, avisos


def _recortar(texto: str) -> str:
    """Protege el contexto: un resultado enorme se paga en todas las vueltas siguientes."""
    maximo = CONFIG.max_chars_resultado
    if len(texto) <= maximo:
        return texto
    return texto[:maximo] + f'... [recortado: {len(texto) - maximo} caracteres más. Filtrá mejor.]'


def ejecutar(ctx: Contexto, nombre: str, argumentos: dict) -> tuple[str, bool]:
    """Ejecuta una herramienta. Devuelve (resultado JSON, es_error)."""
    funcion = IMPLEMENTACIONES.get(nombre)
    if funcion is None:
        return _json({"error": f"Herramienta desconocida: {nombre}. Disponibles: {sorted(IMPLEMENTACIONES)}"}), True
    argumentos, avisos = normalizar_argumentos(nombre, argumentos)
    try:
        resultado = funcion(ctx, **argumentos)
        if avisos:
            resultado = {"avisos": avisos, **resultado}
        return _recortar(_json(resultado)), "error" in resultado
    except TypeError as e:
        return _json({"error": f"Parámetros inválidos para {nombre}: {e}"}), True
    except Exception as e:  # el error vuelve al modelo para que corrija
        try:
            ctx.conn.rollback()
        except Exception:
            pass
        return _json({"error": f"{type(e).__name__}: {e}"}), True
