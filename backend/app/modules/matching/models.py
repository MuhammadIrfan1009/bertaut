from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import GUID, Base, JSONType, StringListType, UTCDateTime, new_uuid, utc_now


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    canonical_name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    aliases: Mapped[list[str]] = mapped_column(StringListType(), nullable=False, default=list)
    related_skills: Mapped[list[str]] = mapped_column(StringListType(), nullable=False, default=list)
    taxonomy_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Analysis(Base):
    __tablename__ = "analyses"
    __table_args__ = (
        CheckConstraint(
            "(owner_user_id IS NOT NULL AND guest_session_id IS NULL) OR "
            "(owner_user_id IS NULL AND guest_session_id IS NOT NULL)",
            name="ck_analyses_exactly_one_owner",
        ),
        Index("ix_analyses_owner_created", "owner_user_id", "created_at"),
        Index("ix_analyses_guest_created", "guest_session_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    owner_user_id: Mapped[str | None] = mapped_column(GUID(), nullable=True)
    guest_session_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("guest_sessions.id", ondelete="CASCADE"), nullable=True
    )
    resume_version_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("resume_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_id: Mapped[str | None] = mapped_column(GUID(), nullable=True)
    job_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONType(), nullable=False, default=dict)
    input_jd_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    locale: Mapped[str] = mapped_column(String(16), nullable=False, default="id-ID")
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    score_numeric: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence_numeric: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    data_coverage: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    insufficient_information: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    insufficient_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    score_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    recommendations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType(), nullable=False, default=list
    )
    keywords_analysis: Mapped[dict[str, Any]] = mapped_column(
        JSONType(), nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True, index=True)

    dimensions: Mapped[list[AnalysisDimension]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan"
    )
    findings: Mapped[list[AnalysisFinding]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan"
    )


class AnalysisDimension(Base):
    __tablename__ = "analysis_dimensions"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    analysis_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dimension: Mapped[str] = mapped_column(String(64), nullable=False)
    weight: Mapped[float] = mapped_column(Float, nullable=False)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONType(), nullable=False, default=list)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")

    analysis: Mapped[Analysis] = relationship(back_populates="dimensions")


class AnalysisFinding(Base):
    __tablename__ = "analysis_findings"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    analysis_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    finding_type: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_reference: Mapped[dict[str, Any] | None] = mapped_column(JSONType(), nullable=True)
    recommendation: Mapped[dict[str, Any] | None] = mapped_column(JSONType(), nullable=True)

    analysis: Mapped[Analysis] = relationship(back_populates="findings")
