import asyncio
import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import async_session_factory, get_async_session
from app.llm.groq import GroqError
from app.models import DocumentKind, GeneratedDocument, Project
from app.services.sow_pipeline import run_sow_with_telemetry

router = APIRouter()


class SOWGenerateBody(BaseModel):
    extra_context: str | None = Field(
        default=None,
        description="Optional additional text merged into retrieval query (e.g. pasted BRD excerpt).",
    )


class SOWRead(BaseModel):
    id: int
    title: str
    body: str
    groq_model: str | None
    meta: dict | None

    model_config = {"from_attributes": True}


class SOWXlsxRef(BaseModel):
    id: int
    title: str
    meta: dict | None


class SOWGenerateResponse(BaseModel):
    document: SOWRead
    xlsx: SOWXlsxRef | None = None


class LatestSOWResponse(BaseModel):
    document: SOWRead | None = None


async def _project_by_id(session: AsyncSession, project_id: int) -> Project:
    res = await session.execute(select(Project).where(Project.id == project_id))
    project = res.scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.post("/{project_id}/sow/generate", response_model=SOWGenerateResponse)
async def generate_sow(
    project_id: int,
    body: SOWGenerateBody,
    session: AsyncSession = Depends(get_async_session),
):
    project = await _project_by_id(session, project_id)
    try:
        md_doc, x_doc = await run_sow_with_telemetry(
            session, project, user=None, extra_context=body.extra_context, emit=None
        )
    except GroqError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"SOW generation failed: {e}") from e

    return SOWGenerateResponse(
        document=SOWRead.model_validate(md_doc),
        xlsx=SOWXlsxRef.model_validate(x_doc) if x_doc else None,
    )


@router.post("/{project_id}/sow/generate-stream")
async def generate_sow_stream(
    project_id: int,
    body: SOWGenerateBody,
):
    """Server-Sent Events: pipeline steps, logs, and completion (JSON lines in SSE data)."""

    async def event_gen():
        async with async_session_factory() as session:
            project = await _project_by_id(session, project_id)
            queue: asyncio.Queue[dict | None] = asyncio.Queue()

            async def emit(obj: dict) -> None:
                await queue.put(obj)

            async def worker() -> None:
                try:
                    await run_sow_with_telemetry(
                        session, project, user=None, extra_context=body.extra_context, emit=emit
                    )
                    await session.commit()
                except GroqError as e:
                    await emit({"type": "error", "message": str(e)})
                    try:
                        await session.rollback()
                    except Exception:
                        pass
                except Exception as e:
                    await emit({"type": "error", "message": f"SOW generation failed: {e}"})
                    try:
                        await session.rollback()
                    except Exception:
                        pass
                finally:
                    await queue.put(None)

            task = asyncio.create_task(worker())
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield f"data: {json.dumps(item)}\n\n"
            await task

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{project_id}/sow/latest", response_model=LatestSOWResponse)
async def latest_sow(
    project_id: int,
    session: AsyncSession = Depends(get_async_session),
):
    await _project_by_id(session, project_id)

    q = await session.execute(
        select(GeneratedDocument)
        .where(
            GeneratedDocument.project_id == project_id,
            GeneratedDocument.kind == DocumentKind.SOW_MARKDOWN.value,
        )
        .order_by(GeneratedDocument.created_at.desc())
        .limit(1)
    )
    doc = q.scalar_one_or_none()
    return LatestSOWResponse(document=doc)


@router.get("/{project_id}/sow/latest/xlsx")
async def download_latest_sow_xlsx(
    project_id: int,
    session: AsyncSession = Depends(get_async_session),
):
    await _project_by_id(session, project_id)

    q = await session.execute(
        select(GeneratedDocument)
        .where(
            GeneratedDocument.project_id == project_id,
            GeneratedDocument.kind == DocumentKind.SOW_XLSX.value,
        )
        .order_by(GeneratedDocument.created_at.desc())
        .limit(1)
    )
    doc = q.scalar_one_or_none()
    if doc is None or not doc.meta:
        raise HTTPException(status_code=404, detail="No Excel export for this project yet")
    key = doc.meta.get("storage_key")
    if not isinstance(key, str):
        raise HTTPException(status_code=404, detail="Excel file reference missing")

    settings = get_settings()
    base = Path(settings.upload_storage_dir).parent / "exports"
    path = base / key
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Excel file not found on disk")

    fname = f"SOW_{project_id}.xlsx"
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=fname,
    )
