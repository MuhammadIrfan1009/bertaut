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

from app.db.base import GUID, Base, JSONType, UTCDateTime, new_uuid, utc_now


class GuestSession(Base):
    __tablename__ = "guest_sessions"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)
    consent_state: Mapped[dict[str, Any]] = mapped_column(
        JSONType(), nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)


class Resume(Base):
    __tablename__ = "resumes"
    __table_args__ = (
        CheckConstraint(
            "(owner_user_id IS NOT NULL AND guest_session_id IS NULL) OR "
            "(owner_user_id IS NULL AND guest_session_id IS NOT NULL)",
            name="ck_resumes_exactly_one_owner",
        ),
        Index("ix_resumes_guest_created", "guest_session_id", "created_at"),
        Index("ix_resumes_owner_created", "owner_user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    owner_user_id: Mapped[str | None] = mapped_column(GUID(), nullable=True, index=True)
    guest_session_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("guest_sessions.id", ondelete="CASCADE"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="Untitled Resume")
    source_file_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    parse_status: Mapped[str] = mapped_column(String(32), nullable=False, default="uploaded")
    active_version_id: Mapped[str | None] = mapped_column(GUID(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    versions: Mapped[list[ResumeVersion]] = relationship(
        back_populates="resume",
        cascade="all, delete-orphan",
        order_by="ResumeVersion.version_no.desc()",
    )


class ResumeVersion(Base):
    __tablename__ = "resume_versions"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    resume_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    structured_content: Mapped[dict[str, Any]] = mapped_column(
        JSONType(), nullable=False, default=dict
    )
    plain_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    parser_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    created_by_user_id: Mapped[str | None] = mapped_column(GUID(), nullable=True)

    resume: Mapped[Resume] = relationship(back_populates="versions")
    experiences: Mapped[list[Experience]] = relationship(
        back_populates="resume_version", cascade="all, delete-orphan"
    )
    educations: Mapped[list[Education]] = relationship(
        back_populates="resume_version", cascade="all, delete-orphan"
    )
    skills: Mapped[list[ResumeSkill]] = relationship(
        back_populates="resume_version", cascade="all, delete-orphan"
    )


class Experience(Base):
    __tablename__ = "experiences"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    resume_version_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("resume_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role_title: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    company: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    start_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    end_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    achievements: Mapped[list[str]] = mapped_column(JSONType(), nullable=False, default=list)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONType(), nullable=False, default=dict)

    resume_version: Mapped[ResumeVersion] = relationship(back_populates="experiences")


class Education(Base):
    __tablename__ = "educations"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    resume_version_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("resume_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    institution: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    degree: Mapped[str | None] = mapped_column(String(255), nullable=True)
    field: Mapped[str | None] = mapped_column(String(255), nullable=True)
    start_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    end_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    resume_version: Mapped[ResumeVersion] = relationship(back_populates="educations")


class ResumeSkill(Base):
    __tablename__ = "resume_skills"
    __table_args__ = (Index("ix_resume_skills_version_skill", "resume_version_id", "skill_id"),)

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    resume_version_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("resume_versions.id", ondelete="CASCADE"), nullable=False
    )
    skill_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("skills.id", ondelete="SET NULL"), nullable=True
    )
    raw_name: Mapped[str] = mapped_column(String(128), nullable=False)
    proficiency: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evidence_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_section: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="parser")

    resume_version: Mapped[ResumeVersion] = relationship(back_populates="skills")
