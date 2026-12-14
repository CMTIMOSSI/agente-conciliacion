"""Búsqueda en el manual de imputación (la parte RAG del agente).

Dos backends, elegibles con MANUAL_BACKEND en el .env:
- local: busca por palabras clave en docs/manual/*.md. No necesita nada instalado.
  Sirve para probar, pero no entiende sinónimos.
- pgvector: busca por significado en la tabla del proyecto RAG (rag_documentos),
  filtrando por el nombre del archivo del manual. Requiere haber ingestado el PDF con n8n.
"""
import math
import re
import unicodedata
from collections import Counter

from .config import CONFIG, RAIZ

PALABRAS_VACIAS = set("""a al ante con de del el en es la las lo los o para por que se si su sus un una
y como cual cuando donde esta este hay mas no sin sobre the qué cuál""".split())


def _normalizar(texto: str) -> list[str]:
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return [t for t in re.findall(r"[a-z0-9_]+", texto) if len(t) > 2 and t not in PALABRAS_VACIAS]


def _paginas_locales() -> list[dict]:
    paginas = []
    for archivo in sorted((RAIZ / "docs" / "manual").glob("*.md")):
        texto = archivo.read_text(encoding="utf-8")
        for bloque in re.split(r"\n(?=## Página )", texto):
            m = re.match(r"## Página (\d+)", bloque)
            if m:
                paginas.append({"archivo": archivo.name, "pagina": int(m.group(1)),
                                "texto": bloque.strip()})
    return paginas


def buscar_local(pregunta: str, k: int = 3) -> list[dict]:
    paginas = _paginas_locales()
    docs = [Counter(_normalizar(p["texto"])) for p in paginas]
    terminos = set(_normalizar(pregunta))
    n = len(docs)
    puntajes = []
    for p, tf in zip(paginas, docs):
        puntaje = 0.0
        for t in terminos:
            df = sum(1 for d in docs if t in d)
            if tf[t]:
                puntaje += (1 + math.log(tf[t])) * math.log(1 + n / df)
        puntajes.append((puntaje, p))
    mejores = sorted(puntajes, key=lambda x: -x[0])[:k]
    return [{"archivo": p["archivo"], "pagina": p["pagina"], "puntaje": round(s, 2),
             "texto": p["texto"][:1500]} for s, p in mejores if s > 0]


def buscar_pgvector(pregunta: str, k: int = 4) -> list[dict]:
    import httpx

    from .db import conectar_admin

    r = httpx.post(f"{CONFIG.ollama_url}/api/embed",
                   json={"model": CONFIG.ollama_embeddings, "input": pregunta}, timeout=120)
    r.raise_for_status()
    vector = r.json()["embeddings"][0]
    with conectar_admin() as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        filas = conn.execute(
            f"""SELECT text, metadata->>'archivo' AS archivo,
                       (metadata->'loc'->>'pageNumber')::int AS pagina,
                       embedding <=> %s::vector AS distancia
                FROM {CONFIG.manual_tabla_pgvector}
                WHERE metadata->>'archivo' ILIKE %s
                ORDER BY distancia LIMIT %s""",
            (str(vector), CONFIG.manual_filtro_archivo, k)).fetchall()
    return [{"archivo": f["archivo"], "pagina": f["pagina"],
             "distancia": round(float(f["distancia"]), 3), "texto": f["text"][:1500]}
            for f in filas]


def buscar_manual(pregunta: str) -> list[dict]:
    if CONFIG.manual_backend == "pgvector":
        return buscar_pgvector(pregunta)
    return buscar_local(pregunta)
