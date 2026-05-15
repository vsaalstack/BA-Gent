from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, String, Text, desc, func
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.generated_document import GeneratedDocument


class ProjectType(StrEnum):
    PRODUCT = "product"
    CUSTOM = "custom"
    MAINTENANCE = "maintenance"
    POC = "poc"


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    name: Mapped[str] = mapped_column(String(255))
    client_name: Mapped[str] = mapped_column(String(255))
    industry: Mapped[str | None] = mapped_column(String(128), nullable=True)
    project_type: Mapped[str] = mapped_column(String(64), default=ProjectType.CUSTOM.value)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    workflow_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    owner: Mapped["User"] = relationship("User", back_populates="projects", lazy="selectin")
    uploads: Mapped[list["Upload"]] = relationship(
        "Upload", back_populates="project", lazy="selectin", cascade="all, delete-orphan"
    )
    pipeline_steps: Mapped[list["PipelineStep"]] = relationship(
        "PipelineStep",
        back_populates="project",
        lazy="selectin",
        order_by="PipelineStep.sort_order",
        cascade="all, delete-orphan",
    )
    generated_documents: Mapped[list[GeneratedDocument]] = relationship(
        GeneratedDocument,
        back_populates="project",
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by=desc(GeneratedDocument.created_at),
    )
