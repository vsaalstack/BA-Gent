"""Aggregate client requirements from notes + upload files for SOW / Excel."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Project, Upload

_TEXT_EXT = frozenset({".txt", ".md", ".markdown", ".csv"})


async def gather_requirements_corpus(session: AsyncSession, project: Project) -> str:
    """
    Build one text block: workspace notes plus per-upload excerpts (text files from disk)
    and placeholders for binary attachments.
    """
    settings = get_settings()
    base = Path(settings.upload_storage_dir)
    parts: list[str] = []

    if (project.notes or "").strip():
        parts.append("## Requirements & notes (workspace)\n\n" + (project.notes or "").strip())

    res = await session.execute(
        select(Upload).where(Upload.project_id == project.id).order_by(Upload.created_at.asc())
    )
    uploads = list(res.scalars().all())
    if not uploads and not parts:
        return (
            "(No requirements captured yet. Add notes in the project workspace and/or upload "
            "documents. Plain text, Markdown, and CSV uploads can be read automatically from storage.)"
        )

    for u in uploads:
        ext = Path(u.original_filename).suffix.lower()
        path = base / u.storage_key
        header = f"\n\n---\n## Upload: {u.original_filename}\n"
        if ext in _TEXT_EXT and path.is_file():
            try:
                raw = path.read_text(encoding="utf-8", errors="replace")
                excerpt = raw.strip()[:80_000]
                if excerpt:
                    parts.append(header + excerpt)
                else:
                    parts.append(header + "(empty file)")
            except OSError:
                parts.append(
                    header + f"(file on disk could not be read: `{path}`). "
                    "Re-upload or paste key excerpts into project notes."
                )
        else:
            parts.append(
                header
                + f"Type: {u.mime_type or 'unknown'} · Size: {u.size_bytes} bytes.\n"
                "Full text is not auto-extracted for this format in the MVP pipeline — "
                "summarise expectations in notes or provide a .txt/.md export of the document."
            )

    return "\n".join(parts).strip()
