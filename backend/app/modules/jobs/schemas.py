from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class JobProviderInfo(BaseModel):
    name: str
    adapter_key: str
    terms_url: str | None = None


class JobRequirementOut(BaseModel):
    requirement_type: str
    text: str
    importance: str


class JobSummaryOut(BaseModel):
    job_id: str
    title: str
    company_name: str
    location: str | None = None
    work_mode: str | None = None
    employment_type: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    currency: str | None = None
    published_at: datetime | None = None
    fetched_at: datetime
    last_seen_at: datetime
    expires_at: datetime | None = None
    status: str
    is_stale: bool
    canonical_url: str
    provider: JobProviderInfo


class JobDetailOut(JobSummaryOut):
    description_text: str
    requirements: list[JobRequirementOut] = Field(default_factory=list)


class ExternalSearchLink(BaseModel):
    label: str
    url: str


class JobListResponse(BaseModel):
    items: list[JobSummaryOut]
    total: int
    page: int
    limit: int
    has_next: bool
    provider_status: Literal["ok", "degraded"] = "ok"
    provider_message: str | None = None
    external_search_links: list[ExternalSearchLink] = Field(default_factory=list)


class JobMatchRequest(BaseModel):
    resume_version_id: str | None = None
    resume_id: str | None = None
    locale: str = Field(default="id-ID", max_length=16)
