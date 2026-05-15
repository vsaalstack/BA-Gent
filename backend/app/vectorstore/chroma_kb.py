"""ChromaDB persistence + retrieval (optional — may be unstable on some Windows environments)."""

from pathlib import Path

import chromadb

from app.core.config import get_settings
from app.knowledge.segments import all_segments
from app.vectorstore.hash_embeddings import BagHashEmbeddingFunction


def _embedding_fn():
    settings = get_settings()
    if settings.chroma_embedding_backend == "onnx":
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

        return DefaultEmbeddingFunction()
    return BagHashEmbeddingFunction(dim=settings.chroma_embedding_dim)


def _collection():
    settings = get_settings()
    path = Path(settings.chroma_persist_directory)
    path.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(path.resolve()))
    ef = _embedding_fn()
    return client.get_or_create_collection(
        name=settings.knowledge_collection,
        embedding_function=ef,
        metadata={"description": "BA OS domain templates and delivery patterns"},
    )


def seed_knowledge_if_empty() -> int:
    """Upsert curated segments when the collection is empty. Returns document count."""
    settings = get_settings()
    if not settings.chroma_enabled:
        return 0
    coll = _collection()
    if coll.count() > 0:
        return coll.count()

    segments = all_segments()
    coll.upsert(
        ids=[s["id"] for s in segments],
        documents=[s["text"] for s in segments],
        metadatas=[{"domain": s["domain"], "topic": s["topic"]} for s in segments],
    )
    return coll.count()


def knowledge_stats_chroma() -> dict:
    coll = _collection()
    n = coll.count()
    domains: set[str] = set()
    if n > 0:
        raw = coll.get(include=["metadatas"])
        for meta in raw.get("metadatas") or []:
            if meta and meta.get("domain"):
                domains.add(str(meta["domain"]))
    return {"chunk_count": n, "domains": sorted(domains)}


def retrieve_chroma(query: str, n_results: int = 10) -> tuple[list[str], list[dict]]:
    coll = _collection()
    if coll.count() == 0:
        return [], []
    res = coll.query(query_texts=[query], n_results=min(n_results, max(1, coll.count())))
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    texts: list[str] = []
    meta_out: list[dict] = []
    for i, d in enumerate(docs):
        if not d:
            continue
        texts.append(d)
        meta_out.append(metas[i] if i < len(metas) and metas[i] else {})
    return texts, meta_out
