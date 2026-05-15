from fastapi import APIRouter

from app.knowledge.retrieval import knowledge_stats
from app.knowledge.segments import all_segments

router = APIRouter()


@router.get("/stats")
async def kb_stats():
    """Chroma collection size + distinct domains."""
    return knowledge_stats()


@router.get("/catalog")
async def kb_catalog():
    """Static catalog of curated segments (ids and metadata only; no embeddings)."""
    segs = all_segments()
    return [
        {"id": s["id"], "domain": s["domain"], "topic": s["topic"]} for s in segs
    ]
