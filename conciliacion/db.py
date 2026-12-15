"""Conexiones a Postgres.

Hay dos conexiones con permisos distintos:
- admin: crea el esquema y carga los escenarios.
- agente: la que usan las herramientas. Solo lectura, salvo ajustes_propuestos.
"""
import psycopg
from psycopg.rows import dict_row

from .config import CONFIG, RAIZ


def conectar_admin() -> psycopg.Connection:
    return psycopg.connect(
        host=CONFIG.db_host, port=CONFIG.db_port, dbname=CONFIG.db_nombre,
        user=CONFIG.db_usuario_admin, password=CONFIG.db_password_admin,
        row_factory=dict_row, autocommit=False,
    )


def conectar_agente() -> psycopg.Connection:
    conn = psycopg.connect(
        host=CONFIG.db_host, port=CONFIG.db_port, dbname=CONFIG.db_nombre,
        user="agente_conciliacion", password=CONFIG.db_password_agente,
        row_factory=dict_row, autocommit=True,
    )
    conn.execute("SET search_path TO conciliacion")
    # Ninguna consulta del agente puede tardar más de esto (también está fijado en el rol)
    conn.execute(f"SET statement_timeout = {int(CONFIG.sql_timeout_ms)}")
    return conn


def crear_esquema() -> None:
    if not CONFIG.db_password_agente:
        raise SystemExit("Falta AGENTE_DB_PASSWORD en el .env (la contraseña del rol de solo lectura del agente).")
    sql_esquema = (RAIZ / "sql" / "01_esquema.sql").read_text(encoding="utf-8")
    sql_rol = (RAIZ / "sql" / "02_rol_agente.sql").read_text(encoding="utf-8")
    with conectar_admin() as conn:
        conn.execute(sql_esquema)
        conn.execute(sql_rol)
        # La contraseña no va en el .sql para no subirla a GitHub
        conn.execute(
            psycopg.sql.SQL("ALTER ROLE agente_conciliacion PASSWORD {}").format(
                psycopg.sql.Literal(CONFIG.db_password_agente)
            )
        )
        conn.commit()
