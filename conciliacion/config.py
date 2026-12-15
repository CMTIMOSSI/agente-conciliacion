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
    mostrar_progreso: bool = os.getenv("MOSTRAR_PROGRESO", "1") == "1"
    max_chars_resultado: int = int(os.getenv("MAX_CHARS_RESULTADO", "6000"))

    manual_backend: str = os.getenv("MANUAL_BACKEND", "local")  # local | pgvector
    manual_tabla_pgvector: str = os.getenv("MANUAL_TABLA_PGVECTOR", "public.rag_documentos")
    manual_filtro_archivo: str = os.getenv("MANUAL_FILTRO_ARCHIVO", "%manual%imputaci%")

    max_pasos_por_diferencia: int = int(os.getenv("MAX_PASOS_POR_DIFERENCIA", "15"))
    evals_repeticiones: int = int(os.getenv("EVALS_REPETICIONES", "3"))


CONFIG = Config()
