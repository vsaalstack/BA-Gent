"""Hybrid retrieval: optional Chroma vectors, with deterministic lexical fallback (same segment corpus)."""

from __future__ import annotations

import re

from app.core.config import get_settings
from app.knowledge.segments import all_segments


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9_]+", text.lower()))


def retrieve_lexical(query: str, n_results: int = 10) -> tuple[list[str], list[dict]]:
    q = _tokens(query)
    if not q:
        segs = all_segments()[:n_results]
        return [s["text"] for s in segs], [{"domain": s["domain"], "topic": s["topic"]} for s in segs]

    scored: list[tuple[float, int, object]] = []
    for i, s in enumerate(all_segments()):
        blob = f"{s['domain']} {s['topic']} {s['text']}"
        t = _tokens(blob)
        overlap = len(q & t)
        # light bonus for industry keyword hits in domain/topic
        dom_bonus = 2.0 if (s["domain"] and s["domain"] in query.lower()) else 0.0
        score = overlap + dom_bonus + 0.01 * len(t)
        scored.append((score, i, s))

    scored.sort(key=lambda x: (-x[0], x[1]))
    top = [x[2] for x in scored[:n_results] if x[0] > 0]
    if not top:
        segs = all_segments()[:n_results]
        return [s["text"] for s in segs], [{"domain": s["domain"], "topic": s["topic"]} for s in segs]

    return [s["text"] for s in top], [{"domain": s["domain"], "topic": s["topic"]} for s in top]


def retrieve_for_query(query: str, n_results: int = 10) -> tuple[list[str], list[dict]]:
    settings = get_settings()
    if settings.chroma_enabled:
        try:
            from app.vectorstore.chroma_kb import retrieve_chroma

            return retrieve_chroma(query, n_results)
        except Exception:
            pass
    return retrieve_lexical(query, n_results)


def knowledge_stats() -> dict:
    settings = get_settings()
    segs = all_segments()
    domains = sorted({s["domain"] for s in segs})
    base = {
        "catalog_chunks": len(segs),
        "domains": domains,
        "chroma_enabled": settings.chroma_enabled,
    }
    if not settings.chroma_enabled:
        base["mode"] = "lexical"
        base["chroma_chunk_count"] = 0
        base["chroma_domains"] = []
        return base
    try:
        from app.vectorstore.chroma_kb import knowledge_stats_chroma

        c = knowledge_stats_chroma()
        return {
            **base,
            "mode": "chroma",
            "chroma_chunk_count": c.get("chunk_count", 0),
            "chroma_domains": c.get("domains", []),
        }
    except Exception:
        base["mode"] = "lexical_fallback"
        base["chroma_chunk_count"] = 0
        base["chroma_domains"] = []
        return base
