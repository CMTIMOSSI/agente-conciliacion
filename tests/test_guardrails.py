"""Etapa 1.2 y 4: lo que el agente NO puede hacer lo garantiza la base de datos, no el prompt."""
import psycopg
import pytest

from conciliacion import escenarios, herramientas


@pytest.fixture(autouse=True)
def datos():
    escenarios.cargar("E2")


def test_no_puede_escribir_en_el_mayor(conn_agente):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn_agente.execute("INSERT INTO asientos_mayor (nro_asiento, cuenta, debe, haber, fecha_contable, "
                            "origen, usuario) VALUES (1, '1311', 1, 0, '2026-11-30', 'manual', 'agente')")


def test_no_puede_modificar_el_core(conn_agente):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn_agente.execute("UPDATE cuotas SET estado = 'cancelada'")


def test_no_puede_ver_las_respuestas_de_las_evals(conn_agente):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn_agente.execute("SELECT * FROM escenarios_esperados")


def test_no_puede_aprobar_sus_propios_ajustes(conn_agente):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn_agente.execute("UPDATE ajustes_propuestos SET estado = 'aprobado'")


def test_proponer_ajuste_queda_en_borrador(conn_agente):
    ctx = herramientas.Contexto(conn=conn_agente, cierre_id=1)
    herramientas.ejecutar(ctx, "proponer_ajuste", {
        "causa": "duplicado_sin_reversar", "cuenta_debe": "1311", "cuenta_haber": "1110",
        "importe": 60000, "evidencia": "OP-5062, manual p. 6"})
    fila = conn_agente.execute("SELECT codigo, estado FROM ajustes_propuestos").fetchone()
    assert fila == {"codigo": "AJ-1-001", "estado": "borrador"}
    assert ctx.ajustes == ["AJ-1-001"]
