from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ApplicationStatus = Literal[
    "Interested",
    "Preparing",
    "Applied",
    "Assessment",
    "Interview",
    "Offer",
    "Rejected",
]


class SavedJobOut(BaseModel):
    saved_job_id: str
    job_id: str
    title: str
    company_name: str
    location: str | None = None
    work_mode: str | None = None
    canonical_url: str
    is_stale: bool
    saved_at: datetime


class SavedJobListResponse(BaseModel):
    items: list[SavedJobOut]


class ApplicationCreateRequest(BaseModel):
    job_id: str | None = None
    external_url: str | None = Field(default=None, max_length=1024)
    company_snapshot: str | None = Field(default=None, max_length=255)
    role_snapshot: str | None = Field(default=None, max_length=255)
    status: ApplicationStatus = "Interested"
    applied_at: datetime | None = None
    follow_up_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=4000)


class ApplicationUpdateRequest(BaseModel):
    status: ApplicationStatus | None = None
    applied_at: datetime | None = None
    follow_up_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=4000)


class ApplicationOut(BaseModel):
    application_id: str
    job_id: str | None = None
    external_url: str | None = None
    company_snapshot: str
    role_snapshot: str
    status: ApplicationStatus
    applied_at: datetime | None = None
    follow_up_at: datetime | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class ApplicationListResponse(BaseModel):
    items: list[ApplicationOut]
