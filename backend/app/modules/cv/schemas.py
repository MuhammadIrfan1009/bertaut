from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

DEFAULT_SECTION_ORDER = [
    "summary",
    "skills",
    "experience",
    "education",
    "projects",
    "certifications",
    "languages",
    "awards",
    "links",
]


class CVContactInfo(BaseModel):
    full_name: str = Field(default="", max_length=255)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=64)
    location: str | None = Field(default=None, max_length=255)


class CVExperienceItem(BaseModel):
    role_title: str = Field(default="", max_length=255)
    company: str = Field(default="", max_length=255)
    location: str | None = Field(default=None, max_length=255)
    start_date: str | None = Field(default=None, max_length=64)
    end_date: str | None = Field(default=None, max_length=64)
    is_current: bool = False
    description: str = Field(default="", max_length=4000)
    achievements: list[str] = Field(default_factory=list)


class CVEducationItem(BaseModel):
    institution: str = Field(default="", max_length=255)
    degree: str | None = Field(default=None, max_length=255)
    field: str | None = Field(default=None, max_length=255)
    start_date: str | None = Field(default=None, max_length=64)
    end_date: str | None = Field(default=None, max_length=64)


class CVProjectItem(BaseModel):
    name: str = Field(default="", max_length=255)
    description: str = Field(default="", max_length=2000)
    url: str | None = Field(default=None, max_length=512)


class CVLinkItem(BaseModel):
    label: str = Field(default="", max_length=128)
    url: str = Field(default="", max_length=512)


class CVStructuredContent(BaseModel):
    contact: CVContactInfo = Field(default_factory=CVContactInfo)
    headline: str = Field(default="", max_length=255)
    summary: str = Field(default="", max_length=4000)
    skills: list[str] = Field(default_factory=list)
    experience: list[CVExperienceItem] = Field(default_factory=list)
    education: list[CVEducationItem] = Field(default_factory=list)
    projects: list[CVProjectItem] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    awards: list[str] = Field(default_factory=list)
    links: list[CVLinkItem] = Field(default_factory=list)
    section_order: list[str] = Field(default_factory=lambda: list(DEFAULT_SECTION_ORDER))


class CVTemplateOut(BaseModel):
    template_id: str
    name: str
    slug: str
    layout_config: dict[str, Any]


class CVTemplateListResponse(BaseModel):
    items: list[CVTemplateOut]


class CVDocumentCreateRequest(BaseModel):
    title: str = Field(default="CV Utama", min_length=1, max_length=255)
    source_resume_id: str | None = None
    template_id: str | None = None
    target_job_id: str | None = None
    content: CVStructuredContent | None = None


class CVDocumentUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    template_id: str | None = None
    status: Literal["draft", "ready", "tailored"] | None = None
    content: CVStructuredContent | None = None


class CVDocumentOut(BaseModel):
    document_id: str
    title: str
    source_resume_id: str | None = None
    target_job_id: str | None = None
    template_id: str | None = None
    template_slug: str | None = None
    version_no: int
    status: str
    content: CVStructuredContent
    created_at: datetime
    updated_at: datetime


class CVDocumentListResponse(BaseModel):
    items: list[CVDocumentOut]


class CVTailorRequest(BaseModel):
    target_job_id: str | None = None
    title: str | None = Field(default=None, max_length=255)


class CVOptimizeRequest(BaseModel):
    target_job_id: str | None = None
    job_title: str | None = Field(default=None, max_length=255)
    job_description: str | None = Field(default=None, max_length=20000)


class CVOptimizeDiffItem(BaseModel):
    id: str
    section: str
    title: str
    before_text: str
    after_text: str
    rationale: str
    source_evidence: str
    requires_user_confirmation: bool


class CVOptimizeResponse(BaseModel):
    document_id: str
    target_job_title: str | None = None
    suggestions: list[CVOptimizeDiffItem]


class CVExportAcceptedResponse(BaseModel):
    document_id: str
    task_id: str
    status: Literal["queued", "running", "completed", "failed"]
    status_url: str
    overflow_warnings: list[str] = Field(default_factory=list)


class CVExportDownloadResponse(BaseModel):
    document_id: str
    download_url: str
    expires_at: datetime
    overflow_warnings: list[str] = Field(default_factory=list)
