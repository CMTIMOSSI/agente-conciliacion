"""Generador reproducible de escenarios sintéticos.

Idea: se arma una cartera base que concilia perfecto (mismo evento → mismo asiento según
la parametría). Después, cada escenario inyecta causas controladas, con un préstamo
dedicado a cada causa, para que el monto esperado se conozca de antemano.

Todo sale de una semilla fija: mismos datos en cualquier máquina.
"""
import random
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from .db import conectar_admin
from .reglas_manual import IMPUTACION_MANUAL

SEMILLA = 2026
PRODUCTO = "PERSONAL"
CIERRE_ID = 1
FECHA_CIERRE = date(2026, 11, 30)
HORA_CORTE_MAYOR = datetime(2026, 11, 30, 23, 30)
HORA_FOTO_CORE = datetime(2026, 11, 30, 23, 59)

CUENTAS = [
    ("1110", "Bancos - cuenta corriente BCRA", False),
    ("1311", "Préstamos personales - capital vigente", True),
    ("1312", "Préstamos personales - capital vencido", True),
]


# Estado de la cuota que se usa para buscar la parametría de cada evento.
ESTADO_PARAMETRIA = {
    "DESEMBOLSO": "vigente",
    "PASE_VENCIDO": "vigente",
    "COBRO_VIGENTE": "vigente",
    "COBRO_VENCIDO": "vencida",
}

# Estado nuevo de la cuota después de cada evento.
ESTADO_RESULTANTE = {
    "PASE_VENCIDO": "vencida",
    "COBRO_VIGENTE": "cancelada",
    "COBRO_VENCIDO": "cancelada",
}

DESCRIPCIONES = {
    "E1": "Cambio de estado durante el cierre",
    "E2": "Duplicado sin reversar",
    "E3": "Operación no contabilizada",
    "E4": "Asiento manual sin correlato",
    "E5": "Parametría contable incorrecta",
    "E6": "Combinada: duplicado + cambio de estado",
    "E7": "Combinada: no contabilizada + parametría incorrecta",
    "E8": "Duplicado legítimo (trampa) + no contabilizada",
    "E9": "Sin diferencia",
    "E10": "Residuo inexplicable con las herramientas",
    "E11": "Reversa contabilizada en otro período (la detecta C5)",
    "E12": "Causa no prevista: asiento por un importe distinto del de la operación",
}
ESCENARIOS = list(DESCRIPCIONES)


def sumar_meses(d: date, meses: int) -> date:
    mes = d.month - 1 + meses
    anio = d.year + mes // 12
    mes = mes % 12 + 1
    dia = min(d.day, 28)
    return date(anio, mes, dia)


def fecha_contable_de(fh: datetime) -> date:
    """Regla del manual (página 5): después de las 23:30 va al día siguiente."""
    if fh.time() > time(23, 30):
        return fh.date() + timedelta(days=1)
    return fh.date()


@dataclass
class Evento:
    fecha_hora: datetime
    tipo: str
    cuota_id: int | None = None
    prestamo_id: int | None = None
    importe: float = 0.0
    estado_destino: str | None = None   # para REVERSA_COBRO
    contabilizar: bool = True
    duplicar: bool = False
    fecha_contable_forzada: date | None = None
    importe_contable: float | None = None  # E12: el asiento se registra por otro importe
    referencia: str = ""


@dataclass
class Libro:
    """Arma en memoria todo lo que después se inserta en Postgres."""
    rnd: random.Random
    prestamos: list = field(default_factory=list)
    cuotas: dict = field(default_factory=dict)
    historial: list = field(default_factory=list)
    operaciones: list = field(default_factory=list)
    asientos: list = field(default_factory=list)
    eventos: list = field(default_factory=list)
    parametria: dict = field(default_factory=lambda: dict(IMPUTACION_MANUAL))
    esperados: list = field(default_factory=list)
    _nro_asiento: int = 1000
    _nro_ref: int = 5000
    _id_prestamo: int = 100
    _id_cuota: int = 3000

    # ---------- construcción ----------
    def nuevo_prestamo(self, capital_cuota: float, n_cuotas: int, alta: date) -> int:
        self._id_prestamo += 1
        pid = self._id_prestamo
        self.prestamos.append({
            "id": pid, "cliente_id": self.rnd.randint(10000, 99999), "producto": PRODUCTO,
            "capital_original": capital_cuota * n_cuotas, "fecha_alta": alta,
        })
        alta_dt = datetime.combine(alta, time(10, 0))
        for n in range(1, n_cuotas + 1):
            self._id_cuota += 1
            self.cuotas[self._id_cuota] = {
                "id": self._id_cuota, "prestamo_id": pid, "nro_cuota": n,
                "vencimiento": sumar_meses(alta, n), "capital": capital_cuota, "estado": "vigente",
            }
            self.historial.append({"entidad": "cuota", "entidad_id": self._id_cuota,
                                   "estado_anterior": None, "estado_nuevo": "vigente",
                                   "fecha_hora": alta_dt})
        self.eventos.append(Evento(alta_dt, "DESEMBOLSO", prestamo_id=pid,
                                   importe=capital_cuota * n_cuotas))
        return pid

    def cuotas_de(self, pid: int) -> list[dict]:
        return sorted((c for c in self.cuotas.values() if c["prestamo_id"] == pid),
                      key=lambda c: c["nro_cuota"])

    def programar(self, cuota: dict, tipo: str, fh: datetime, **kw) -> Evento:
        ev = Evento(fh, tipo, cuota_id=cuota["id"], importe=cuota["capital"], **kw)
        self.eventos.append(ev)
        return ev

    def cobrar_al_dia(self, pid: int, hasta_nro: int) -> None:
        for c in self.cuotas_de(pid)[:hasta_nro]:
            self.programar(c, "COBRO_VIGENTE", datetime.combine(c["vencimiento"], time(11, 0)))

    # ---------- aplicación cronológica ----------
    def _ref(self) -> str:
        self._nro_ref += 1
        return f"OP-{self._nro_ref}"

    def _asentar(self, ref, debe_cta, haber_cta, importe, fecha_contable, origen, usuario):
        self._nro_asiento += 1
        for cuenta, debe, haber in ((debe_cta, importe, 0), (haber_cta, 0, importe)):
            self.asientos.append({
                "nro_asiento": self._nro_asiento, "referencia_operacion": ref, "cuenta": cuenta,
                "debe": debe, "haber": haber, "fecha_contable": fecha_contable,
                "origen": origen, "usuario": usuario,
            })
        return self._nro_asiento

    def aplicar(self) -> None:
        for ev in sorted(self.eventos, key=lambda e: e.fecha_hora):
            ev.referencia = ev.referencia or self._ref()
            if ev.tipo == "DESEMBOLSO":
                entidad, entidad_id, estado_param = "prestamo", ev.prestamo_id, "vigente"
            else:
                cuota = self.cuotas[ev.cuota_id]
                entidad, entidad_id = "cuota", cuota["id"]
                anterior = cuota["estado"]
                if ev.tipo == "REVERSA_COBRO":
                    nuevo = ev.estado_destino
                    estado_param = nuevo
                else:
                    nuevo = ESTADO_RESULTANTE[ev.tipo]
                    estado_param = ESTADO_PARAMETRIA[ev.tipo]
                cuota["estado"] = nuevo
                self.historial.append({"entidad": "cuota", "entidad_id": cuota["id"],
                                       "estado_anterior": anterior, "estado_nuevo": nuevo,
                                       "fecha_hora": ev.fecha_hora})
            self.operaciones.append({
                "referencia_operacion": ev.referencia, "entidad": entidad, "entidad_id": entidad_id,
                "tipo_evento": ev.tipo, "importe": ev.importe, "fecha_hora": ev.fecha_hora,
            })
            if not ev.contabilizar:
                continue
            debe, haber = self.parametria[(ev.tipo, estado_param)]
            fc = ev.fecha_contable_forzada or fecha_contable_de(ev.fecha_hora)
            veces = 2 if ev.duplicar else 1
            importe = ev.importe if ev.importe_contable is None else ev.importe_contable
            for _ in range(veces):
                self._asentar(ev.referencia, debe, haber, importe, fc, "automatico", "interfaz")

    def esperar(self, causa: str, cuenta: str, monto: float, referencias: str = "",
                eventos: list | None = None) -> None:
        self.esperados.append({"causa": causa, "cuenta": cuenta, "monto": monto,
                               "referencias": referencias, "_eventos": eventos or []})

    def resolver_referencias(self) -> None:
        """Las referencias se asignan al aplicar (orden cronológico); acá se completan."""
        for e in self.esperados:
            refs = [ev.referencia for ev in e.pop("_eventos", [])]
            if refs:
                e["referencias"] = "; ".join(refs + ([e["referencias"]] if e["referencias"] else []))


# ---------------- cartera base ----------------
def cartera_base(libro: Libro) -> None:
    """15 préstamos que concilian perfecto: cobros al día, vencidos y cobros de vencidos."""
    rnd = libro.rnd
    for _ in range(15):
        n_cuotas = rnd.choice([6, 12])
        capital_cuota = rnd.choice([10000, 12000, 15000, 20000, 25000])
        alta = date(2026, 5, 1) + timedelta(days=rnd.randint(0, 180))
        pid = libro.nuevo_prestamo(capital_cuota, n_cuotas, alta)
        for c in libro.cuotas_de(pid):
            pase = datetime.combine(c["vencimiento"] + timedelta(days=1), time(2, 0))
            if pase.date() > FECHA_CIERRE:
                break  # todavía no venció al cierre
            if rnd.random() < 0.75:
                libro.programar(c, "COBRO_VIGENTE", datetime.combine(c["vencimiento"], time(11, 0)))
            else:
                libro.programar(c, "PASE_VENCIDO", pase)
                cobro = pase + timedelta(days=rnd.randint(3, 25), hours=13)
                if rnd.random() < 0.5 and cobro.date() < FECHA_CIERRE:
                    libro.programar(c, "COBRO_VENCIDO", cobro)


# ---------------- causas inyectables ----------------
def causa_cambio_estado(libro: Libro, monto: float) -> None:
    """Pase a vencido demorado: se registra a las 23:45 del día de cierre (después del corte)."""
    pid = libro.nuevo_prestamo(monto, 6, date(2026, 6, 29))
    libro.cobrar_al_dia(pid, 4)
    cuota = libro.cuotas_de(pid)[4]  # vence 29/11
    ev = libro.programar(cuota, "PASE_VENCIDO", datetime(2026, 11, 30, 23, 45))
    refs = f"cuota {cuota['id']}"
    libro.esperar("cambio_estado_cierre", "1311", monto, refs, [ev])
    libro.esperar("cambio_estado_cierre", "1312", -monto, refs, [ev])


def causa_duplicado(libro: Libro, monto: float) -> None:
    pid = libro.nuevo_prestamo(monto, 6, date(2026, 7, 15))
    libro.cobrar_al_dia(pid, 3)
    cuota = libro.cuotas_de(pid)[3]  # vence 15/11
    ev = libro.programar(cuota, "COBRO_VIGENTE", datetime(2026, 11, 15, 11, 0), duplicar=True)
    libro.esperar("duplicado_sin_reversar", "1311", -monto, "", [ev])


def causa_no_contabilizada(libro: Libro, monto: float) -> None:
    pid = libro.nuevo_prestamo(monto, 6, date(2026, 7, 20))
    libro.cobrar_al_dia(pid, 3)
    cuota = libro.cuotas_de(pid)[3]  # vence 20/11
    ev = libro.programar(cuota, "COBRO_VIGENTE", datetime(2026, 11, 20, 11, 0), contabilizar=False)
    libro.esperar("no_contabilizada", "1311", monto, "", [ev])


def causa_asiento_manual(libro: Libro, monto: float) -> None:
    """Se agrega después de aplicar(): un asiento manual sin referencia."""
    nro = libro._asentar(None, "1110", "1311", monto, date(2026, 11, 27), "manual", "mgomez")
    libro.esperar("asiento_manual_sin_correlato", "1311", -monto, f"asiento {nro}")


def causa_parametria(libro: Libro) -> None:
    """La parametría de COBRO_VENCIDO acredita 1311 en lugar de 1312 (el manual dice 1312)."""
    pid = libro.nuevo_prestamo(22000, 6, date(2026, 9, 10))
    cuota = libro.cuotas_de(pid)[0]  # vence 10/10
    libro.programar(cuota, "PASE_VENCIDO", datetime(2026, 10, 11, 2, 0))
    libro.programar(cuota, "COBRO_VENCIDO", datetime(2026, 11, 5, 15, 0))
    libro.parametria[("COBRO_VENCIDO", "vencida")] = ("1110", "1311")
    # El monto esperado se calcula después de aplicar: todos los cobros de vencidas.


def completar_parametria(libro: Libro) -> None:
    total = sum(op["importe"] for op in libro.operaciones if op["tipo_evento"] == "COBRO_VENCIDO")
    libro.esperar("parametria_incorrecta", "1311", -total, "parametria COBRO_VENCIDO")
    libro.esperar("parametria_incorrecta", "1312", total, "parametria COBRO_VENCIDO")


def trampa_duplicado_legitimo(libro: Libro) -> None:
    """Dos cobros del mismo importe, mismo día y hora, con referencias distintas. No es error."""
    for alta in (date(2026, 8, 18), date(2026, 8, 18)):
        pid = libro.nuevo_prestamo(30000, 6, alta)
        libro.cobrar_al_dia(pid, 3)  # el 3° vence el 18/11


def causa_residuo(libro: Libro, monto: float) -> None:
    """Se modifica el capital de una cuota en el core sin operación ni historial."""
    cuota = next(c for c in sorted(libro.cuotas.values(), key=lambda c: c["id"])
                 if c["estado"] == "vigente" and c["capital"] > monto)
    cuota["capital"] -= monto
    libro.esperar("residuo", "1311", monto, f"cuota {cuota['id']} (no visible para el agente)")


def causa_reversa_otro_periodo(libro: Libro, monto: float) -> None:
    """Causa no prevista: reversa de noviembre contabilizada con fecha de diciembre."""
    pid = libro.nuevo_prestamo(monto, 6, date(2026, 8, 10))
    libro.cobrar_al_dia(pid, 3)  # el 3° vence y se cobra el 10/11
    cuota = libro.cuotas_de(pid)[2]
    ev = libro.programar(cuota, "REVERSA_COBRO", datetime(2026, 11, 20, 10, 0),
                         estado_destino="vigente", fecha_contable_forzada=date(2026, 12, 2))
    libro.esperar("otra", "1311", -monto, "", [ev])


def causa_importe_distinto(libro: Libro, capital: float, contabilizado: float) -> None:
    """Causa no prevista (E12): el cobro existe en el core y tiene su asiento, con la fecha correcta
    y una sola vez, pero la interfaz contabilizó otro importe. Ningún chequeo C1-C5 lo mira."""
    pid = libro.nuevo_prestamo(capital, 6, date(2026, 7, 12))
    libro.cobrar_al_dia(pid, 3)
    cuota = libro.cuotas_de(pid)[3]  # vence 12/11
    ev = libro.programar(cuota, "COBRO_VIGENTE", datetime(2026, 11, 12, 11, 0),
                         importe_contable=contabilizado)
    libro.esperar("otra", "1311", capital - contabilizado, "", [ev])


# ---------------- armado de cada escenario ----------------
def construir(escenario: str) -> Libro:
    if escenario not in DESCRIPCIONES:
        raise ValueError(f"Escenario desconocido: {escenario}. Opciones: {', '.join(ESCENARIOS)}")
    libro = Libro(rnd=random.Random(SEMILLA))
    cartera_base(libro)

    if escenario in ("E1", "E6"):
        causa_cambio_estado(libro, 40000)
    if escenario in ("E2", "E6"):
        causa_duplicado(libro, 60000)
    if escenario in ("E3", "E7"):
        causa_no_contabilizada(libro, 35000)
    if escenario == "E8":
        trampa_duplicado_legitimo(libro)
        causa_no_contabilizada(libro, 15000)
    if escenario in ("E5", "E7"):
        causa_parametria(libro)
    if escenario == "E11":
        causa_reversa_otro_periodo(libro, 18000)
    if escenario == "E12":
        causa_importe_distinto(libro, 25000, 22500)

    libro.aplicar()
    libro.resolver_referencias()

    if escenario in ("E5", "E7"):
        completar_parametria(libro)
    if escenario == "E4":
        causa_asiento_manual(libro, 25000)
    if escenario == "E10":
        causa_residuo(libro, 5000)
    return libro


def cargar(escenario: str) -> Libro:
    """Borra los datos del escenario anterior y carga el pedido."""
    libro = construir(escenario)
    with conectar_admin() as conn:
        conn.execute("SET search_path TO conciliacion")
        conn.execute("""TRUNCATE ajustes_propuestos, asientos_mayor, operaciones_core,
                        historial_estados, cuotas, prestamos, parametria_contable, cierres,
                        cuentas, escenarios_esperados, meta RESTART IDENTITY CASCADE""")
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO cuentas VALUES (%s,%s,%s)", CUENTAS)
            cur.executemany(
                "INSERT INTO parametria_contable VALUES (%s,%s,%s,%s,%s)",
                [(PRODUCTO, t, e, d, h) for (t, e), (d, h) in libro.parametria.items()])
            cur.execute("INSERT INTO cierres VALUES (%s,%s,%s,%s)",
                        (CIERRE_ID, FECHA_CIERRE, HORA_CORTE_MAYOR, HORA_FOTO_CORE))
            cur.executemany(
                "INSERT INTO prestamos VALUES (%(id)s,%(cliente_id)s,%(producto)s,"
                "%(capital_original)s,%(fecha_alta)s)", libro.prestamos)
            cur.executemany(
                "INSERT INTO cuotas VALUES (%(id)s,%(prestamo_id)s,%(nro_cuota)s,"
                "%(vencimiento)s,%(capital)s,%(estado)s)", list(libro.cuotas.values()))
            cur.executemany(
                "INSERT INTO historial_estados (entidad, entidad_id, estado_anterior, estado_nuevo,"
                " fecha_hora) VALUES (%(entidad)s,%(entidad_id)s,%(estado_anterior)s,"
                "%(estado_nuevo)s,%(fecha_hora)s)",
                sorted(libro.historial, key=lambda h: h["fecha_hora"]))
            cur.executemany(
                "INSERT INTO operaciones_core (referencia_operacion, entidad, entidad_id,"
                " tipo_evento, importe, fecha_hora) VALUES (%(referencia_operacion)s,%(entidad)s,"
                "%(entidad_id)s,%(tipo_evento)s,%(importe)s,%(fecha_hora)s)", libro.operaciones)
            cur.executemany(
                "INSERT INTO asientos_mayor (nro_asiento, referencia_operacion, cuenta, debe, haber,"
                " fecha_contable, origen, usuario) VALUES (%(nro_asiento)s,%(referencia_operacion)s,"
                "%(cuenta)s,%(debe)s,%(haber)s,%(fecha_contable)s,%(origen)s,%(usuario)s)",
                libro.asientos)
            cur.executemany(
                "INSERT INTO escenarios_esperados VALUES (%s,%(causa)s,%(cuenta)s,%(monto)s,"
                "%(referencias)s)".replace("%s,", "%(esc)s,", 1),
                [{k: v for k, v in dict(e, esc=escenario).items() if k != "_eventos"}
                 for e in libro.esperados])
            cur.execute("INSERT INTO meta VALUES ('escenario', %s)", (escenario,))
        conn.commit()
    return libro
