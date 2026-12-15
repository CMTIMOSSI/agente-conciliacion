"""Configuración leída del archivo .env (o de variables de entorno)."""
import os
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _cargar_env(ruta: Path) -> None:
    """Lee un .env simple (CLAVE=valor). Las variables ya definidas no se pisan."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


_cargar_env(RAIZ / ".env")

# Precios USD por millón de tokens (entrada, salida). Verificar en
# https://platform.claude.com/docs/en/about-claude/pricing antes de publicar resultados.
PRECIOS_USD_POR_MTOK = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}


@dataclass(frozen=True)
class Config:
    db_host: str = os.getenv("DB_HOST", "localhost")
    db_port: int = int(os.getenv("DB_PORT", "5432"))
    db_nombre: str = os.getenv("DB_NAME", "postgres")
    db_usuario_admin: str = os.getenv("DB_USER", "postgres")
    db_password_admin: str = os.getenv("DB_PASSWORD", os.getenv("POSTGRES_PASSWORD", ""))
    db_password_agente: str = os.getenv("AGENTE_DB_PASSWORD", "")

    llm_proveedor: str = os.getenv("LLM_PROVEEDOR", "ollama")  # ollama | anthropic
    anthropic_modelo: str = os.getenv("ANTHROPIC_MODELO", "claude-haiku-5-5")
    ollama_url: str = os.getenv("OLLAMA_URL", "http://localhost:11434")
    ollama_modelo: str = os.getenv("OLLAMA_MODELO", "qwen2.5:7b")
    ollama_embeddings: str = os.getenv("OLLAMA_EMBEDDINGS", "nomic-embed-text")
    ollama_num_ctx: int = int(os.getenv("OLLAMA_NUM_CTX", "16384"))  # Ollama corta en silencio si es chico
    ollama_num_predict: int = int(os.getenv("OLLAMA_NUM_PREDICT", "2048"))  # tope de tokens por respuesta
    # Modelos con razonamiento (qwen3, qwen3.5): "false" lo apaga (más rápido en CPU). Vacío: no se envía.
    ollama_think: str = os.getenv("OLLAMA_THINK", "")
    mostrar_progreso: bool = os.getenv("MOSTRAR_PROGRESO", "1") == "1"
    max_chars_resultado: int = int(os.getenv("MAX_CHARS_RESULTADO", "6000"))

    manual_backend: str = os.getenv("MANUAL_BACKEND", "local")  # local | pgvector
    manual_tabla_pgvector: str = os.getenv("MANUAL_TABLA_PGVECTOR", "public.rag_documentos")
    manual_filtro_archivo: str = os.getenv("MANUAL_FILTRO_ARCHIVO", "%manual%imputaci%")

    # ---- Guardrails de gasto y tiempo (ver docs/04, sección Guardrails por etapa) ----
    max_pasos_por_diferencia: int = int(os.getenv("MAX_PASOS_POR_DIFERENCIA", "15"))
    max_tokens_por_investigacion: int = int(os.getenv("MAX_TOKENS_POR_INVESTIGACION", "300000"))
    max_segundos_por_investigacion: int = int(os.getenv("MAX_SEGUNDOS_POR_INVESTIGACION", "1800"))
    max_usd_por_investigacion: float = float(os.getenv("MAX_USD_POR_INVESTIGACION", "0.50"))
    max_usd_evals: float = float(os.getenv("MAX_USD_EVALS", "5.00"))
    max_ajustes_por_investigacion: int = int(os.getenv("MAX_AJUSTES_POR_INVESTIGACION", "5"))
    anthropic_max_tokens: int = int(os.getenv("ANTHROPIC_MAX_TOKENS", "4096"))
    anthropic_timeout_s: int = int(os.getenv("ANTHROPIC_TIMEOUT_S", "120"))
    sql_timeout_ms: int = int(os.getenv("SQL_TIMEOUT_MS", "10000"))
    evals_repeticiones: int = int(os.getenv("EVALS_REPETICIONES", "3"))


CONFIG = Config()
