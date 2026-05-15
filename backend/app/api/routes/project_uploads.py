import hashlib
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_async_session
from app.models import Project, Upload, UploadStatus

router = APIRouter()

BLOCKED_EXT = frozenset(
    {".exe", ".bat", ".cmd", ".msi", ".dll", ".scr", ".com", ".pif", ".vbs", ".js", ".jar"}
)
ALLOWED_EXT = frozenset(
    {
        ".pdf",
        ".doc",
        ".docx",
        ".xls",
        ".xlsx",
        ".csv",
        ".txt",
        ".md",
        ".markdown",
        ".json",
        ".xml",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".zip",
    }
)


class UploadRead(BaseModel):
    id: int
    original_filename: str
    mime_type: str | None
    size_bytes: int
    status: str
    sha256: str | None

    model_config = {"from_attributes": True}


def _safe_filename(name: str) -> str:
    base = Path(name).name
    cleaned = re.sub(r"[^a-zA-Z0-9._\- ]+", "", base).strip()
    return (cleaned or "file")[:200]


async def _get_project(session: AsyncSession, project_id: int) -> Project:
    res = await session.execute(select(Project).where(Project.id == project_id))
    project = res.scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.get("/{project_id}/uploads", response_model=list[UploadRead])
async def list_uploads(
    project_id: int,
    session: AsyncSession = Depends(get_async_session),
):
    await _get_project(session, project_id)
    q = await session.execute(
        select(Upload).where(Upload.project_id == project_id).order_by(Upload.created_at.desc())
    )
    return list(q.scalars().all())


@router.post("/{project_id}/uploads", response_model=UploadRead)
async def upload_requirement_file(
    project_id: int,
    session: AsyncSession = Depends(get_async_session),
    file: UploadFile = File(...),
    append_notes_raw: str = Form("false"),
):
    append_notes = append_notes_raw.lower() in ("true", "1", "yes", "on")
    settings = get_settings()
    project = await _get_project(session, project_id)

    raw_name = file.filename or "upload"
    ext = Path(raw_name).suffix.lower()
    if ext in BLOCKED_EXT:
        raise HTTPException(status_code=400, detail=f"Blocked file type: {ext}")
    if ext not in ALLOWED_EXT:
        raise HTTPException(
            status_code=400,
            detail=f"Extension {ext or '(none)'} not allowed. Allowed: {', '.join(sorted(ALLOWED_EXT))}",
        )

    content = await file.read()
    max_b = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_b:
        raise HTTPException(status_code=413, detail=f"File too large (max {settings.max_upload_mb} MB)")

    digest = hashlib.sha256(content).hexdigest()
    uid = uuid.uuid4().hex
    safe = _safe_filename(raw_name)
    rel_key = f"{project_id}/{uid}_{safe}"

    base = Path(settings.upload_storage_dir)
    dest = base / rel_key
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content)

    extracted: str | None = None
    if append_notes and ext in {".txt", ".md", ".markdown", ".csv"}:
        extracted = content.decode("utf-8", errors="replace")[:100_000]

    row = Upload(
        project_id=project_id,
        original_filename=raw_name,
        storage_key=rel_key,
        mime_type=file.content_type,
        size_bytes=len(content),
        sha256=digest,
        status=UploadStatus.COMPLETED.value,
        metadata_json={"append_to_notes": append_notes},
    )
    session.add(row)

    if extracted is not None and append_notes:
        header = f"\n\n---\n## Attachment: {raw_name}\n\n"
        project.notes = (project.notes or "").strip() + header + extracted

    await session.commit()
    await session.refresh(row)
    return row
