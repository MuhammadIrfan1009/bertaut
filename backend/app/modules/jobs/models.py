from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import GUID, Base, JSONType, UTCDateTime, new_uuid, utc_now


class JobProvider(Base):
    __tablename__ = "job_providers"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    adapter_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    terms_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    api_base_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    retention_policy: Mapped[dict[str, Any]] = mapped_column(
        JSONType(), nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("provider_id", "external_job_id", name="uq_jobs_provider_external_id"),
        Index(
            "ix_jobs_search_filters",
            "location",
            "work_mode",
            "employment_type",
            "published_at",
        ),
        Index("ix_jobs_canonical_url", "canonical_url"),
    )

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    provider_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("job_providers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_job_id: Mapped[str] = mapped_column(String(255), nullable=False)
    canonical_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    work_mode: Mapped[str | None] = mapped_column(String(64), nullable=True)
    employment_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    salary_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    salary_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(16), nullable=True)
    description_text: Mapped[str] = mapped_column(Text, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")

    provider: Mapped[JobProvider] = relationship()
    requirements: Mapped[list[JobRequirement]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )


class JobRequirement(Base):
    __tablename__ = "job_requirements"
    __table_args__ = (Index("ix_job_requirements_job_skill", "job_id", "normalized_skill_id"),)

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    job_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
    )
    requirement_type: Mapped[str] = mapped_column(String(64), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_skill_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("skills.id", ondelete="SET NULL"), nullable=True
    )
    importance: Mapped[str] = mapped_column(String(32), nullable=False, default="required")
    evidence_span: Mapped[dict[str, Any]] = mapped_column(JSONType(), nullable=False, default=dict)

    job: Mapped[Job] = relationship(back_populates="requirements")
