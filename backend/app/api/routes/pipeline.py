from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models import PipelineStep, Project

router = APIRouter()


class PipelineStepRead(BaseModel):
    id: int
    step_key: str
    sort_order: int
    status: str
    duration_ms: int | None
    tokens_used: int | None
    cost_usd: str | None
    model: str | None
    error_message: str | None
    detail_json: dict | None

    model_config = {"from_attributes": True}


@router.get("/{project_id}/pipeline", response_model=list[PipelineStepRead])
async def list_pipeline(
    project_id: int,
    session: AsyncSession = Depends(get_async_session),
):
    res = await session.execute(select(Project).where(Project.id == project_id))
    if res.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Project not found")

    q = await session.execute(
        select(PipelineStep)
        .where(PipelineStep.project_id == project_id)
        .order_by(PipelineStep.sort_order.asc(), PipelineStep.id.asc())
    )
    return list(q.scalars().all())
