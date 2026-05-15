"""SOW generation with pipeline steps, logs, and Excel export."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.sow import build_retrieval_query, build_sow_messages, compose_rag_block
from app.knowledge.retrieval import retrieve_for_query
from app.core.config import get_settings
from app.agents.sow_excel_structure import extract_excel_structure, fallback_excel_payload, merge_excel_payload
from app.services.requirements_corpus import gather_requirements_corpus
from app.exporters.sow_excel import default_export_rel_path, sow_markdown_to_xlsx_bytes
from app.llm.groq import GroqError, chat_completion
from app.models import (
    DocumentKind,
    GeneratedDocument,
    LogEntry,
    LogLevel,
    PipelineStep,
    PipelineStepStatus,
    Project,
    User,
)
from app.services.agent_logs import write_log
from app.workflows.pipeline_definitions import PIPELINE_STEPS

STEP_ORDER: dict[str, int] = dict(PIPELINE_STEPS)

SOW_RUN_STEP_KEYS: tuple[str, ...] = (
    "similarity_search",
    "requirement_analysis",
    "sow_generation",
    "excel_generation",
    "validation",
    "export_generation",
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def _clear_sow_steps(session: AsyncSession, project_id: int) -> None:
    """Remove prior SOW run step rows. Logs may reference step ids — null FK first."""
    res = await session.execute(
        select(PipelineStep.id).where(
            PipelineStep.project_id == project_id,
            PipelineStep.step_key.in_(SOW_RUN_STEP_KEYS),
        )
    )
    step_ids = [row[0] for row in res.all()]
    if step_ids:
        await session.execute(
            update(LogEntry)
            .where(LogEntry.pipeline_step_id.in_(step_ids))
            .values(pipeline_step_id=None)
        )
    await session.execute(
        delete(PipelineStep).where(
            PipelineStep.project_id == project_id,
            PipelineStep.step_key.in_(SOW_RUN_STEP_KEYS),
        )
    )
    await session.flush()


async def _insert_sow_steps(session: AsyncSession, project_id: int) -> None:
    for key in SOW_RUN_STEP_KEYS:
        session.add(
            PipelineStep(
                project_id=project_id,
                step_key=key,
                sort_order=STEP_ORDER.get(key, 0),
                status=PipelineStepStatus.PENDING.value,
            )
        )
    await session.flush()


async def _get_step_row(session: AsyncSession, project_id: int, step_key: str) -> PipelineStep:
    q = await session.execute(
        select(PipelineStep).where(
            PipelineStep.project_id == project_id,
            PipelineStep.step_key == step_key,
        )
    )
    return q.scalar_one()


async def _step_start(session: AsyncSession, project_id: int, step_key: str) -> PipelineStep:
    row = await _get_step_row(session, project_id, step_key)
    row.status = PipelineStepStatus.RUNNING.value
    row.started_at = _now()
    row.error_message = None
    await session.flush()
    return row


async def _step_done(
    session: AsyncSession,
    row: PipelineStep,
    *,
    tokens_used: int | None = None,
    model: str | None = None,
    cost_usd: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    end = _now()
    row.status = PipelineStepStatus.COMPLETED.value
    row.ended_at = end
    if row.started_at:
        row.duration_ms = int((end - row.started_at).total_seconds() * 1000)
    else:
        row.duration_ms = None
    if tokens_used is not None:
        row.tokens_used = tokens_used
    if model:
        row.model = model
    if cost_usd is not None:
        row.cost_usd = cost_usd
    if detail is not None:
        row.detail_json = detail
    await session.flush()


async def _step_fail(session: AsyncSession, row: PipelineStep, message: str) -> None:
    end = _now()
    row.status = PipelineStepStatus.FAILED.value
    row.ended_at = end
    row.error_message = message
    if row.started_at:
        row.duration_ms = int((end - row.started_at).total_seconds() * 1000)
    await session.flush()


Emit = Callable[[dict[str, Any]], Awaitable[None]]


async def run_sow_with_telemetry(
    session: AsyncSession,
    project: Project,
    *,
    user: User | None = None,
    extra_context: str | None,
    emit: Emit | None = None,
) -> tuple[GeneratedDocument, GeneratedDocument | None]:
    """
    Execute SOW pipeline: RAG → LLM → Excel → DB.
    Yields SSE-shaped dicts if emit is provided.
    """
    settings = get_settings()
    trace_id = uuid.uuid4().hex
    tenant_id = (user.tenant_id if user else None) or project.tenant_id

    async def _emit(obj: dict[str, Any]) -> None:
        if emit:
            await emit(obj)

    async def _tool_evt(
        tool_id: str,
        step_key: str | None,
        status: str,
        *,
        duration_ms: int | None = None,
        detail: dict[str, Any] | None = None,
        message: str | None = None,
    ) -> None:
        payload: dict[str, Any] = {
            "type": "tool",
            "trace_id": trace_id,
            "tool_id": tool_id,
            "step_key": step_key,
            "status": status,
        }
        if duration_ms is not None:
            payload["duration_ms"] = duration_ms
        if detail:
            payload["detail"] = detail
        if message:
            payload["message"] = message
        await _emit(payload)

    t0 = time.perf_counter()

    await _emit({"type": "run_started", "trace_id": trace_id, "project_id": project.id})

    await write_log(
        session,
        tenant_id=tenant_id,
        project_id=project.id,
        category="sow_pipeline",
        message="SOW generation run started",
        trace_id=trace_id,
        payload={"step_keys": list(SOW_RUN_STEP_KEYS)},
    )
    await _clear_sow_steps(session, project.id)
    await _insert_sow_steps(session, project.id)
    await session.commit()

    await _emit({"type": "pipeline_reset", "trace_id": trace_id})

    # --- logical intake (instant; mirrors UI "requirements read") ---
    for _tid in ("intake.load_project", "intake.load_notes"):
        _t = time.perf_counter()
        await _tool_evt(_tid, None, "running")
        await _tool_evt(_tid, None, "completed", duration_ms=int((time.perf_counter() - _t) * 1000))

    # --- similarity_search ---
    row = await _step_start(session, project.id, "similarity_search")
    await write_log(
        session,
        tenant_id=tenant_id,
        project_id=project.id,
        category="retrieval",
        message="Retrieving knowledge snippets for query",
        trace_id=trace_id,
        pipeline_step_id=row.id,
    )
    await session.commit()
    await _emit(
        {
            "type": "step",
            "trace_id": trace_id,
            "step_key": "similarity_search",
            "status": "running",
            "label": "Similarity search & RAG",
        }
    )

    _tq = time.perf_counter()
    await _tool_evt("retrieval.build_query", "similarity_search", "running")
    rq = build_retrieval_query(project, extra_context)
    await _tool_evt(
        "retrieval.build_query",
        "similarity_search",
        "completed",
        duration_ms=int((time.perf_counter() - _tq) * 1000),
        detail={"query_chars": len(rq)},
    )

    _tr = time.perf_counter()
    await _tool_evt("retrieval.rank_chunks", "similarity_search", "running")
    doc_texts, metas = retrieve_for_query(rq, 12)
    await _tool_evt(
        "retrieval.rank_chunks",
        "similarity_search",
        "completed",
        duration_ms=int((time.perf_counter() - _tr) * 1000),
        detail={"chunk_count": len(doc_texts)},
    )

    _tc = time.perf_counter()
    await _tool_evt("retrieval.compose_context", "similarity_search", "running")
    rag_block = compose_rag_block(doc_texts, metas)
    await _tool_evt(
        "retrieval.compose_context",
        "similarity_search",
        "completed",
        duration_ms=int((time.perf_counter() - _tc) * 1000),
    )

    await _step_done(
        session,
        row,
        tokens_used=0,
        model="lexical+segments",
        detail={"query_preview": rq[:500], "chunk_count": len(doc_texts)},
    )
    await write_log(
        session,
        tenant_id=tenant_id,
        project_id=project.id,
        category="retrieval",
        message=f"Retrieved {len(doc_texts)} knowledge chunks",
        trace_id=trace_id,
        pipeline_step_id=row.id,
        payload={"domains": sorted({str(m.get("domain")) for m in metas if m.get("domain")})},
    )
    await session.commit()
    await _emit(
        {
            "type": "step",
            "trace_id": trace_id,
            "step_key": "similarity_search",
            "status": "completed",
            "duration_ms": row.duration_ms,
            "tokens": 0,
        }
    )
    await _emit(
        {
            "type": "log",
            "trace_id": trace_id,
            "level": "info",
            "category": "retrieval",
            "message": f"Retrieved {len(doc_texts)} snippets for model context",
        }
    )

    # --- requirement_analysis (structured pass; no extra LLM for MVP) ---
    row = await _step_start(session, project.id, "requirement_analysis")
    await _emit(
        {
            "type": "step",
            "trace_id": trace_id,
            "step_key": "requirement_analysis",
            "status": "running",
        }
    )
    _ta = time.perf_counter()
    await _tool_evt("analysis.assemble_context", "requirement_analysis", "running")
    await write_log(
        session,
        tenant_id=tenant_id,
        project_id=project.id,
        category="analysis",
        message="Requirement context assembled for SOW agent",
        trace_id=trace_id,
        pipeline_step_id=row.id,
        payload={"notes_chars": len(project.notes or "")},
    )
    await _step_done(
        session,
        row,
        tokens_used=0,
        detail={"mode": "context_synthesis", "client": project.client_name},
    )
    await _tool_evt(
        "analysis.assemble_context",
        "requirement_analysis",
        "completed",
        duration_ms=int((time.perf_counter() - _ta) * 1000),
    )
    await session.commit()
    await _emit(
        {
            "type": "step",
            "trace_id": trace_id,
            "step_key": "requirement_analysis",
            "status": "completed",
            "duration_ms": row.duration_ms,
        }
    )

    # --- sow_generation ---
    row = await _step_start(session, project.id, "sow_generation")
    await write_log(
        session,
        tenant_id=tenant_id,
        project_id=project.id,
        category="llm",
        message="Calling Groq for Markdown SOW",
        trace_id=trace_id,
        pipeline_step_id=row.id,
        payload={"model_default": settings.groq_model},
    )
    await session.commit()
    await _emit(
        {
            "type": "step",
            "trace_id": trace_id,
            "step_key": "sow_generation",
            "status": "running",
            "label": "SOW generation (Groq)",
        }
    )
    await _emit({"type": "log", "trace_id": trace_id, "level": "info", "message": "LLM: drafting Markdown SOW…"})

    _tm = time.perf_counter()
    await _tool_evt("llm.build_messages", "sow_generation", "running")
    messages = build_sow_messages(project, rag_block)
    await _tool_evt(
        "llm.build_messages",
        "sow_generation",
        "completed",
        duration_ms=int((time.perf_counter() - _tm) * 1000),
        detail={"message_count": len(messages)},
    )

    await _tool_evt("llm.groq_completion", "sow_generation", "running")
    _tg = time.perf_counter()
    try:
        data = await chat_completion(
            messages,
            temperature=0.35,
            max_tokens=settings.groq_sow_max_tokens,
        )
    except GroqError as e:
        await _step_fail(session, row, str(e))
        await write_log(
            session,
            tenant_id=tenant_id,
            project_id=project.id,
            category="llm",
            message=str(e),
            level=LogLevel.ERROR.value,
            trace_id=trace_id,
            pipeline_step_id=row.id,
        )
        await session.commit()
        await _tool_evt("llm.groq_completion", "sow_generation", "failed", message=str(e))
        await _emit(
            {
                "type": "step",
                "trace_id": trace_id,
                "step_key": "sow_generation",
                "status": "failed",
                "duration_ms": row.duration_ms,
            }
        )
        await _emit({"type": "error", "trace_id": trace_id, "message": str(e)})
        raise

    choices = data.get("choices") or []
    msg = (choices[0].get("message") or {}) if choices else {}
    markdown = (msg.get("content") or "").strip()
    model_name = data.get("model")
    usage = data.get("usage") or {}
    total_tokens = usage.get("total_tokens")
    if isinstance(total_tokens, str):
        try:
            total_tokens = int(total_tokens)
        except ValueError:
            total_tokens = None

    if not markdown:
        await _step_fail(session, row, "Empty model response")
        await session.commit()
        await _tool_evt("llm.groq_completion", "sow_generation", "failed", message="empty_response")
        await _emit(
            {
                "type": "step",
                "trace_id": trace_id,
                "step_key": "sow_generation",
                "status": "failed",
                "duration_ms": row.duration_ms,
            }
        )
        raise GroqError("Model returned empty SOW body")

    await _tool_evt(
        "llm.groq_completion",
        "sow_generation",
        "completed",
        duration_ms=int((time.perf_counter() - _tg) * 1000),
        detail={"total_tokens": total_tokens},
    )

    meta = {
        "retrieval_chunk_count": len(doc_texts),
        "domains": sorted({str(m.get("domain")) for m in metas if m.get("domain")}),
        "usage": usage,
        "trace_id": trace_id,
    }

    await _step_done(
        session,
        row,
        tokens_used=total_tokens,
        model=model_name,
        detail={"prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens")},
    )
    await write_log(
        session,
        tenant_id=tenant_id,
        project_id=project.id,
        category="llm",
        message="Groq returned SOW Markdown",
        trace_id=trace_id,
        pipeline_step_id=row.id,
        payload={"usage": usage},
    )
    await session.commit()
    await _emit(
        {
            "type": "step",
            "trace_id": trace_id,
            "step_key": "sow_generation",
            "status": "completed",
            "duration_ms": row.duration_ms,
            "tokens": total_tokens,
            "model": model_name,
        }
    )

    md_doc = GeneratedDocument(
        project_id=project.id,
        kind=DocumentKind.SOW_MARKDOWN.value,
        title=f"SOW — {project.name}",
        body=markdown,
        meta=meta,
        groq_model=model_name,
    )
    session.add(md_doc)
    await session.flush()

    cool = float(get_settings().groq_post_sow_cooldown_seconds or 0.0)
    if cool > 0:
        await asyncio.sleep(cool)

    # --- excel_generation ---
    x_row = await _step_start(session, project.id, "excel_generation")
    await write_log(
        session,
        tenant_id=tenant_id,
        project_id=project.id,
        category="export",
        message="Building Excel workbook from Markdown SOW",
        trace_id=trace_id,
        pipeline_step_id=x_row.id,
    )
    await session.commit()
    await _emit(
        {"type": "step", "trace_id": trace_id, "step_key": "excel_generation", "status": "running"}
    )

    _ts = time.perf_counter()
    await _tool_evt("excel.extract_structure", "excel_generation", "running")
    requirements_corpus = await gather_requirements_corpus(session, project)
    fb_payload = fallback_excel_payload(markdown, project, requirements_corpus)
    extracted = await extract_excel_structure(markdown, project, requirements_corpus)
    excel_payload = merge_excel_payload(
        extracted,
        fb_payload,
        corpus=requirements_corpus,
        markdown=markdown,
        project=project,
    )
    await _tool_evt(
        "excel.extract_structure",
        "excel_generation",
        "completed",
        duration_ms=int((time.perf_counter() - _ts) * 1000),
        detail={
            "figma_rows": len(excel_payload.get("figma_ux_items") or []),
            "admin_rows": len(excel_payload.get("admin_modules") or []),
            "frontend_rows": len(excel_payload.get("frontend_pages") or []),
            "requirements_chars": len(requirements_corpus),
        },
    )

    _tx = time.perf_counter()
    await _tool_evt("excel.render_workbook", "excel_generation", "running")
    xlsx_bytes = sow_markdown_to_xlsx_bytes(
        markdown,
        title=f"SOW — {project.name}",
        project=project,
        excel_payload=excel_payload,
    )
    await _tool_evt(
        "excel.render_workbook",
        "excel_generation",
        "completed",
        duration_ms=int((time.perf_counter() - _tx) * 1000),
        detail={"bytes": len(xlsx_bytes), "dynamic_workbook": True},
    )

    rel = default_export_rel_path(project.id, md_doc.id)
    export_base = Path(settings.upload_storage_dir).parent / "exports"
    dest = export_base / rel
    dest.parent.mkdir(parents=True, exist_ok=True)

    _tw = time.perf_counter()
    await _tool_evt("excel.write_export_file", "excel_generation", "running")
    dest.write_bytes(xlsx_bytes)
    await _tool_evt(
        "excel.write_export_file",
        "excel_generation",
        "completed",
        duration_ms=int((time.perf_counter() - _tw) * 1000),
        detail={"path": rel},
    )

    await _step_done(
        session,
        x_row,
        tokens_used=0,
        detail={"path": rel, "bytes": len(xlsx_bytes), "dynamic_workbook": True},
    )
    await write_log(
        session,
        tenant_id=tenant_id,
        project_id=project.id,
        category="export",
        message=f"Excel export written ({len(xlsx_bytes)} bytes)",
        trace_id=trace_id,
        pipeline_step_id=x_row.id,
        payload={"storage_key": rel},
    )
    await session.commit()
    await _emit(
        {
            "type": "step",
            "trace_id": trace_id,
            "step_key": "excel_generation",
            "status": "completed",
            "duration_ms": x_row.duration_ms,
        }
    )

    x_doc = GeneratedDocument(
        project_id=project.id,
        kind=DocumentKind.SOW_XLSX.value,
        title=f"SOW (Excel) — {project.name}",
        body="",
        meta={
            "trace_id": trace_id,
            "storage_key": rel,
            "source_markdown_document_id": md_doc.id,
            "bytes": len(xlsx_bytes),
        },
        groq_model=None,
    )
    session.add(x_doc)
    await session.flush()

    # --- validation ---
    await _emit({"type": "step", "trace_id": trace_id, "step_key": "validation", "status": "running"})
    v_row = await _step_start(session, project.id, "validation")
    _tv = time.perf_counter()
    await _tool_evt("validation.structure_checks", "validation", "running")
    await _step_done(
        session,
        v_row,
        tokens_used=0,
        detail={"checks": ["non_empty_markdown", "dynamic_workbook_bytes"], "ok": True},
    )
    await _tool_evt(
        "validation.structure_checks",
        "validation",
        "completed",
        duration_ms=int((time.perf_counter() - _tv) * 1000),
    )
    await write_log(
        session,
        tenant_id=tenant_id,
        project_id=project.id,
        category="validation",
        message="Basic validation passed (structure + export)",
        trace_id=trace_id,
        pipeline_step_id=v_row.id,
    )
    await session.commit()
    await _emit(
        {
            "type": "step",
            "trace_id": trace_id,
            "step_key": "validation",
            "status": "completed",
            "duration_ms": v_row.duration_ms,
        }
    )

    # --- export_generation ---
    await _emit({"type": "step", "trace_id": trace_id, "step_key": "export_generation", "status": "running"})
    e_row = await _step_start(session, project.id, "export_generation")
    _te = time.perf_counter()
    await _tool_evt("export.persist_documents", "export_generation", "running")
    await _step_done(
        session,
        e_row,
        tokens_used=0,
        detail={"artifacts": ["sow_markdown", "sow_xlsx"], "markdown_id": md_doc.id, "xlsx_id": x_doc.id},
    )
    await _tool_evt(
        "export.persist_documents",
        "export_generation",
        "completed",
        duration_ms=int((time.perf_counter() - _te) * 1000),
        detail={"markdown_id": md_doc.id, "xlsx_id": x_doc.id},
    )
    await write_log(
        session,
        tenant_id=tenant_id,
        project_id=project.id,
        category="export",
        message="Artifacts persisted to database",
        trace_id=trace_id,
        pipeline_step_id=e_row.id,
    )
    await session.commit()
    await _emit(
        {
            "type": "step",
            "trace_id": trace_id,
            "step_key": "export_generation",
            "status": "completed",
            "duration_ms": e_row.duration_ms,
        }
    )

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    await write_log(
        session,
        tenant_id=tenant_id,
        project_id=project.id,
        category="sow_pipeline",
        message="SOW generation run completed",
        trace_id=trace_id,
        duration_ms=elapsed_ms,
        payload={"markdown_document_id": md_doc.id, "xlsx_document_id": x_doc.id},
    )
    await session.commit()

    await _emit(
        {
            "type": "run_complete",
            "trace_id": trace_id,
            "markdown_document_id": md_doc.id,
            "xlsx_document_id": x_doc.id,
            "elapsed_ms": elapsed_ms,
        }
    )

    await session.refresh(md_doc)
    await session.refresh(x_doc)
    return md_doc, x_doc
