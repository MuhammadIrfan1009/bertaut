from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class GuestSessionCreateRequest(BaseModel):
    consent_accepted: bool = True
    privacy_notice_version: str = "v1"


class GuestSessionResponse(BaseModel):
    session_id: str
    session_token: str
    expires_at: datetime
    consent_state: dict[str, Any]


class ResumeEvidenceRef(BaseModel):
    page: int | None = None
    section: str | None = None
    snippet: str | None = None


class ResumeExperienceInput(BaseModel):
    role_title: str = Field(default="", max_length=255)
    company: str = Field(default="", max_length=255)
    location: str | None = Field(default=None, max_length=255)
    start_date: str | None = Field(default=None, max_length=64)
    end_date: str | None = Field(default=None, max_length=64)
    is_current: bool = False
    description: str = Field(default="", max_length=4000)
    achievements: list[str] = Field(default_factory=list)
    evidence: ResumeEvidenceRef | None = None
    confidence: float = 1.0


class ResumeEducationInput(BaseModel):
    institution: str = Field(default="", max_length=255)
    degree: str | None = Field(default=None, max_length=255)
    field: str | None = Field(default=None, max_length=255)
    start_date: str | None = Field(default=None, max_length=64)
    end_date: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=2000)
    confidence: float = 1.0


class ResumeSkillInput(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    canonical_name: str | None = None
    proficiency: str | None = Field(default=None, max_length=64)
    evidence_text: str | None = Field(default=None, max_length=1000)
    evidence_section: str | None = Field(default=None, max_length=64)
    confidence: float = 1.0


class StructuredResumeContent(BaseModel):
    headline: str | None = Field(default=None, max_length=255)
    summary: str | None = Field(default=None, max_length=4000)
    location: str | None = Field(default=None, max_length=255)
    languages: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    projects: list[dict[str, Any]] = Field(default_factory=list)
    experiences: list[ResumeExperienceInput] = Field(default_factory=list)
    educations: list[ResumeEducationInput] = Field(default_factory=list)
    skills: list[ResumeSkillInput] = Field(default_factory=list)
    low_confidence_fields: list[str] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)


class ResumeVersionResponse(BaseModel):
    version_id: str
    resume_id: str
    version_no: int
    source_type: Literal["upload", "manual", "editor", "ai"]
    parser_version: str
    plain_text: str = ""
    structured_content: StructuredResumeContent
    created_at: datetime


class ResumeMetadataResponse(BaseModel):
    resume_id: str
    title: str
    mime_type: str | None = None
    file_size: int | None = None
    page_count: int | None = None
    parse_status: str
    active_version_id: str | None = None
    active_version: ResumeVersionResponse | None = None
    created_at: datetime


class ManualResumeCreateRequest(BaseModel):
    title: str = Field(default="CV Manual", min_length=1, max_length=255)
    structured_content: StructuredResumeContent


class ResumeVersionUpdateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    structured_content: StructuredResumeContent
