"""RAG + Groq SOW generation."""

from app.core.config import get_settings
from app.knowledge.retrieval import retrieve_for_query
from app.llm.groq import chat_completion
from app.models import Project


def build_retrieval_query(project: Project, extra_context: str | None) -> str:
    return (
        " ".join(
            filter(
                None,
                [
                    project.industry or "",
                    project.project_type or "",
                    project.name,
                    project.client_name,
                    (project.notes or "")[:6000],
                    extra_context or "",
                ],
            )
        ).strip()
        or "software delivery project"
    )


def compose_rag_block(doc_texts: list[str], metas: list[dict]) -> str:
    """Join retrieved chunks into one Markdown block for the LLM."""
    rag_block = "\n\n---\n\n".join(
        f"[{m.get('domain', '?')} / {m.get('topic', '?')}]\n{t}"
        for t, m in zip(doc_texts, metas, strict=True)
    )
    if not rag_block:
        rag_block = (
            "(Knowledge base returned no chunks. Ensure Chroma is seeded — "
            "restart API with database_init_on_startup enabled.)"
        )
    return rag_block


def retrieve_and_build_rag_block(
    project: Project,
    extra_context: str | None,
    *,
    n_chunks: int = 12,
) -> tuple[list[str], list[dict], str, str]:
    q = build_retrieval_query(project, extra_context)
    doc_texts, metas = retrieve_for_query(q, n_chunks)
    rag_block = compose_rag_block(doc_texts, metas)
    return doc_texts, metas, rag_block, q


def build_sow_messages(project: Project, rag_block: str) -> list[dict[str, str]]:
    system = (
        "You are a principal-level IT business analyst and engagement lead. "
        "You write implementation-ready enterprise Statements of Work in Markdown. "
        "Be precise, use tables where helpful, and mark unknowns as [CLARIFICATION NEEDED]. "
        "Do not fabricate client-specific facts; when information is missing, state "
        "assumptions explicitly."
    )
    user = f"""Create a Statement of Work (Markdown) for the following engagement.

## Engagement summary
- Project: {project.name}
- Client: {project.client_name}
- Industry label: {project.industry or "Not specified"}
- Project type: {project.project_type}

## Requirements / notes from client (may be partial)
{project.notes or "(No notes captured — infer sensible placeholders and list assumptions.)"}

## Retrieved internal knowledge snippets (patterns; not client-specific)
{rag_block}

Instructions:
- Use the snippets to ensure completeness: roles, admin modules, workflows, integrations, risks, and milestone patterns that fit the industry label.
- If snippets conflict with client notes, prioritize client notes and document the tension under Assumptions.
- Include these sections in order (use `##` headings): Executive Summary; Business Objectives; Scope (In / Out); Deliverables; Roles & Responsibilities (table); Technical Approach & Architecture Assumptions; Integrations; Data, Security & Compliance; Milestones & Phases (table); Assumptions & Dependencies; Risks & Mitigations; Change Control; Acceptance Criteria; Commercial placeholders (effort bands, not a binding quote unless data supports it).
- Length: thorough and professional.
"""
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


async def generate_sow_markdown(
    project: Project,
    *,
    extra_context: str | None = None,
) -> tuple[str, dict, str | None]:
    """
    Retrieve knowledge-base chunks from Chroma, then call Groq to draft a Markdown SOW.
    Returns (markdown_body, meta_dict, model_name).
    """
    settings = get_settings()
    doc_texts, metas, rag_block, _q = retrieve_and_build_rag_block(project, extra_context)
    messages = build_sow_messages(project, rag_block)
    data = await chat_completion(
        messages,
        temperature=0.35,
        max_tokens=settings.groq_sow_max_tokens,
    )
    choices = data.get("choices") or []
    msg = (choices[0].get("message") or {}) if choices else {}
    content = msg.get("content") or ""
    meta = {
        "retrieval_chunk_count": len(doc_texts),
        "domains": sorted({str(m.get("domain")) for m in metas if m.get("domain")}),
        "usage": data.get("usage"),
    }
    return content, meta, data.get("model")
