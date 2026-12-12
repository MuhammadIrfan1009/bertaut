from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

CareerStage = Literal[
    "student",
    "fresh_graduate",
    "job_seeker",
    "professional",
    "career_switcher",
]


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=2, max_length=255)
    career_stage: CareerStage = "job_seeker"


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    user_id: str
    email: str | None
    display_name: str
    locale: str
    created_at: datetime


class CareerProfileOut(BaseModel):
    career_stage: str
    headline: str | None = None
    summary: str | None = None
    target_roles: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    work_modes: list[str] = Field(default_factory=list)
    employment_types: list[str] = Field(default_factory=list)
    salary_min: int | None = None
    salary_max: int | None = None


class CareerProfileUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=255)
    career_stage: CareerStage | None = None
    headline: str | None = Field(default=None, max_length=255)
    summary: str | None = Field(default=None, max_length=4000)
    target_roles: list[str] | None = None
    preferred_locations: list[str] | None = None
    work_modes: list[str] | None = None
    employment_types: list[str] | None = None
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)


class AuthResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut
    career_profile: CareerProfileOut


class MeResponse(BaseModel):
    user: UserOut
    career_profile: CareerProfileOut


class GuestTransferRequest(BaseModel):
    guest_session_token: str | None = None
    consent_confirmed: bool
    resume_ids: list[str] = Field(default_factory=list)
    analysis_ids: list[str] = Field(default_factory=list)


class GuestTransferResponse(BaseModel):
    transferred_resume_ids: list[str]
    transferred_analysis_ids: list[str]


class WorkspaceResumeItem(BaseModel):
    resume_id: str
    title: str
    parse_status: str
    active_version_id: str | None = None
    created_at: datetime


class WorkspaceAnalysisItem(BaseModel):
    analysis_id: str
    resume_version_id: str
    status: str
    score: int | None
    insufficient_information: bool
    job_snapshot: dict[str, Any]
    created_at: datetime


class WorkspaceOverviewResponse(BaseModel):
    user: UserOut
    career_profile: CareerProfileOut
    resumes: list[WorkspaceResumeItem]
    analyses: list[WorkspaceAnalysisItem]
    saved_jobs_count: int
    applications_count: int


class AccountDeleteResponse(BaseModel):
    deleted: bool
    deleted_files: int
    deleted_resumes: int
    deleted_analyses: int
