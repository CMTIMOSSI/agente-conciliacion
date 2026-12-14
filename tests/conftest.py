import pytest


@pytest.fixture(scope="session", autouse=True)
def base_lista():
    """Crea el esquema una vez. Si no hay Postgres, se saltean los tests de base de datos."""
    try:
        from conciliacion.db import crear_esquema
        crear_esquema()
    except Exception as e:  # sin base: los tests que la usan se saltean
        pytest.skip(f"Sin Postgres disponible: {e}", allow_module_level=True)


@pytest.fixture
def conn_agente():
    from conciliacion.db import conectar_agente
    conn = conectar_agente()
    yield conn
    conn.close()


@pytest.fixture
def conn_admin():
    from conciliacion.db import conectar_admin
    conn = conectar_admin()
    conn.execute("SET search_path TO conciliacion")
    yield conn
    conn.rollback()
    conn.close()
