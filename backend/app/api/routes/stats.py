from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models import DocumentKind, GeneratedDocument, Project

router = APIRouter()


@router.get("/overview")
async def stats_overview(session: AsyncSession = Depends(get_async_session)):
    """
    Dashboard counts for the home page.
    SOWs = rows of Markdown SOW artifacts (one per successful generation run).
    """
    project_count = await session.scalar(select(func.count()).select_from(Project)) or 0
    sow_count = await session.scalar(
        select(func.count())
        .select_from(GeneratedDocument)
        .where(GeneratedDocument.kind == DocumentKind.SOW_MARKDOWN.value)
    ) or 0
    return {
        "project_count": int(project_count),
        "sow_generated_count": int(sow_count),
    }
