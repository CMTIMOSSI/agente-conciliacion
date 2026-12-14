"""Chequeo previo: antes de lanzar una hora de evals, confirmar que todo responde.

Cada chequeo dice qué falló y cómo arreglarlo.
"""
import time

from .config import CONFIG


def _ok(msg):
    print(f"  ✅ {msg}")


def _mal(msg, arreglo):
    print(f"  ❌ {msg}\n     → {arreglo}")


def verificar() -> bool:
    todo_ok = True
    print("Base de datos")
    try:
        from .db import conectar_admin, conectar_agente
        with conectar_admin() as conn:
            existe = conn.execute(
                "SELECT 1 FROM information_schema.schemata WHERE schema_name = 'conciliacion'").fetchone()
        _ok(f"Conexión como {CONFIG.db_usuario_admin} a {CONFIG.db_host}:{CONFIG.db_port}")
        if existe:
            _ok("Esquema 'conciliacion' creado")
            with conectar_agente() as conn:
                conn.execute("SELECT 1 FROM cierres LIMIT 1")
            _ok("Rol de solo lectura del agente")
        else:
            todo_ok = False
            _mal("Falta el esquema", "python -m conciliacion esquema")
    except Exception as e:
        todo_ok = False
        _mal(f"No conecta: {e}", "¿Docker Desktop abierto y 'docker compose up -d' en rag-local? "
                                 "¿DB_PASSWORD y DB_PORT en .env?")

    print(f"Modelo ({CONFIG.llm_proveedor})")
    if CONFIG.llm_proveedor == "ollama":
        try:
            import httpx
            modelos = [m["name"] for m in httpx.get(f"{CONFIG.ollama_url}/api/tags", timeout=10).json()["models"]]
            _ok(f"Ollama responde en {CONFIG.ollama_url}")
            nombre = CONFIG.ollama_modelo if ":" in CONFIG.ollama_modelo else CONFIG.ollama_modelo + ":latest"
            if nombre in modelos:
                _ok(f"Modelo {nombre} descargado")
            else:
                todo_ok = False
                _mal(f"Falta el modelo {nombre} (hay: {', '.join(modelos) or 'ninguno'})",
                     f"ollama pull {CONFIG.ollama_modelo}")
        except ModuleNotFoundError as e:
            todo_ok = False
            _mal(f"Falta una librería: {e}", "pip install -r requirements.txt (con el .venv activado)")
        except Exception as e:
            todo_ok = False
            _mal(f"Ollama no responde: {e}", "Abrí Ollama (o 'ollama serve') y revisá OLLAMA_URL en .env")
    elif CONFIG.llm_proveedor == "anthropic":
        import os
        if os.getenv("ANTHROPIC_API_KEY"):
            _ok("ANTHROPIC_API_KEY configurada")
        else:
            todo_ok = False
            _mal("Falta ANTHROPIC_API_KEY", "Agregala al .env")

    if todo_ok:
        print("Tool use (una llamada de prueba; con Ollama la primera tarda porque carga el modelo)")
        try:
            from .llm import crear_llm
            llm = crear_llm()
            herramienta = [{"name": "obtener_diferencias", "description": "Devuelve las diferencias de un cierre.",
                            "input_schema": {"type": "object", "properties": {"cierre_id": {"type": "integer"}},
                                             "required": ["cierre_id"]}}]
            t0 = time.perf_counter()
            r = llm.responder("Usá las herramientas disponibles.",
                              [{"rol": "usuario", "texto": "Traé las diferencias del cierre 1."}], herramienta)
            seg = time.perf_counter() - t0
            if r.llamadas and r.llamadas[0].nombre == "obtener_diferencias":
                _ok(f"El modelo llamó a la herramienta correctamente ({seg:.0f}s)")
            else:
                todo_ok = False
                _mal(f"El modelo no usó la herramienta. Respondió: {r.texto[:120]!r}",
                     "Probá un modelo con tool use: qwen2.5:7b, llama3.1:8b")
        except Exception as e:
            todo_ok = False
            _mal(f"Falló la llamada: {e}", "Revisá que el modelo esté descargado y Ollama abierto")

    print(f"Manual ({CONFIG.manual_backend})")
    try:
        from .manual import buscar_manual
        r = buscar_manual("a qué cuenta se imputa el cobro de una cuota vencida")
        if r:
            _ok(f"Responde: página {r[0]['pagina']} de {r[0]['archivo']}")
        else:
            todo_ok = False
            _mal("No encontró nada", "Con pgvector: ingestá el PDF del manual con n8n y revisá MANUAL_FILTRO_ARCHIVO")
    except Exception as e:
        todo_ok = False
        _mal(f"Falló: {e}", "Con pgvector: Ollama con nomic-embed-text y la tabla del RAG")

    print("\nListo para correr." if todo_ok else "\nHay cosas para arreglar antes de correr las evals.")
    return todo_ok
