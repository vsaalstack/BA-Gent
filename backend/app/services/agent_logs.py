"""Persist structured agent / pipeline logs."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LogEntry, LogLevel


async def write_log(
    session: AsyncSession,
    *,
    tenant_id: int | None,
    project_id: int | None,
    category: str,
    message: str,
    level: str = LogLevel.INFO.value,
    payload: dict[str, Any] | None = None,
    trace_id: str | None = None,
    pipeline_step_id: int | None = None,
    duration_ms: int | None = None,
) -> LogEntry:
    row = LogEntry(
        tenant_id=tenant_id,
        project_id=project_id,
        pipeline_step_id=pipeline_step_id,
        level=level,
        category=category,
        message=message,
        payload=payload,
        trace_id=trace_id,
        duration_ms=duration_ms,
    )
    session.add(row)
    await session.flush()
    return row
