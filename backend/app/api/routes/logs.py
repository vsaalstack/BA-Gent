from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models import LogEntry, Project

router = APIRouter()


class LogEntryRead(BaseModel):
    id: int
    level: str
    category: str
    message: str
    payload: dict | None
    trace_id: str | None
    duration_ms: int | None
    created_at: object

    model_config = {"from_attributes": True}


@router.get("/{project_id}/logs", response_model=list[LogEntryRead])
async def list_project_logs(
    project_id: int,
    session: AsyncSession = Depends(get_async_session),
    limit: int = Query(default=200, ge=1, le=2000),
    category: str | None = None,
):
    res = await session.execute(select(Project).where(Project.id == project_id))
    if res.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Project not found")

    stmt = select(LogEntry).where(LogEntry.project_id == project_id)
    if category:
        stmt = stmt.where(LogEntry.category == category)
    stmt = stmt.order_by(LogEntry.id.desc()).limit(limit)
    q = await session.execute(stmt)
    rows = list(q.scalars().all())
    rows.reverse()
    return rows
