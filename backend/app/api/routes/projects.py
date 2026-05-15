from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_async_session
from app.models import Project, Tenant, User

router = APIRouter()


class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    client_name: str = Field(..., min_length=1, max_length=255)
    industry: str | None = Field(None, max_length=128)
    project_type: str = Field(default="custom", max_length=64)
    notes: str | None = None
    tenant_id: int | None = None
    owner_id: int | None = None


class ProjectRead(BaseModel):
    id: int
    name: str
    client_name: str
    industry: str | None
    project_type: str
    notes: str | None

    model_config = {"from_attributes": True}


class ProjectUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    client_name: str | None = Field(None, min_length=1, max_length=255)
    industry: str | None = Field(None, max_length=128)
    project_type: str | None = Field(None, max_length=64)
    notes: str | None = None


@router.post("", response_model=ProjectRead)
async def create_project(body: ProjectCreate, session: AsyncSession = Depends(get_async_session)):
    tenant_id = body.tenant_id
    owner_id = body.owner_id

    if tenant_id is None:
        res = await session.execute(select(Tenant).limit(1))
        tenant = res.scalar_one_or_none()
        if tenant is None:
            tenant = Tenant(name="Default Org", slug="default")
            session.add(tenant)
            await session.flush()
        tenant_id = tenant.id

    if owner_id is None:
        res = await session.execute(select(User).limit(1))
        user = res.scalar_one_or_none()
        if user is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "No user in database. Enable BOOTSTRAP_DEFAULT_USER in backend/.env and restart the API, "
                    "or insert a user row manually."
                ),
            )
        owner_id = user.id

    project = Project(
        tenant_id=tenant_id,
        owner_id=owner_id,
        name=body.name,
        client_name=body.client_name,
        industry=body.industry,
        project_type=body.project_type,
        notes=body.notes,
    )
    session.add(project)
    await session.commit()
    await session.refresh(project)
    return project


@router.get("", response_model=list[ProjectRead])
async def list_projects(session: AsyncSession = Depends(get_async_session)):
    res = await session.execute(select(Project).order_by(Project.created_at.desc()))
    return list(res.scalars().all())


@router.get("/{project_id}", response_model=ProjectRead)
async def get_project(project_id: int, session: AsyncSession = Depends(get_async_session)):
    res = await session.execute(select(Project).where(Project.id == project_id))
    project = res.scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.patch("/{project_id}", response_model=ProjectRead)
async def update_project(
    project_id: int,
    body: ProjectUpdate,
    session: AsyncSession = Depends(get_async_session),
):
    res = await session.execute(select(Project).where(Project.id == project_id))
    project = res.scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(project, k, v)
    await session.commit()
    await session.refresh(project)
    return project
