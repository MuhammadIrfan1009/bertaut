from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class JobDescriptionInput(BaseModel):
    source: Literal["pasted_jd", "indexed_job"] = "pasted_jd"
    job_id: str | None = None
    title: str = Field(min_length=2, max_length=255)
    company: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=255)
    work_mode: str | None = Field(default=None, max_length=64)
    employment_type: str | None = Field(default=None, max_length=64)
    description: str = Field(min_length=10, max_length=20000)


class AnalysisCreateRequest(BaseModel):
    resume_version_id: str
    job: JobDescriptionInput
    locale: str = Field(default="id-ID", max_length=16)


class AnalysisAcceptedResponse(BaseModel):
    analysis_id: str
    task_id: str
    status: Literal["queued", "running", "completed", "failed"]
    status_url: str


class AnalysisDimensionResponse(BaseModel):
    name: str
    weight: float
    score: int | None
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    explanation: str


class AnalysisFindingResponse(BaseModel):
    id: str
    finding_type: str
    label: str
    status: Literal["matched", "partial", "not_found_in_resume", "unclear"]
    evidence_text: str | None = None
    source_reference: dict[str, Any] | None = None


class KeywordMatchItem(BaseModel):
    keyword: str
    canonical_name: str | None = None
    match_type: Literal["exact", "semantic", "missing"]
    evidence_location: str | None = None
    suggested_placement: str | None = None


class KeywordsAnalysisResponse(BaseModel):
    required: list[KeywordMatchItem] = Field(default_factory=list)
    preferred: list[KeywordMatchItem] = Field(default_factory=list)


class RecommendationItem(BaseModel):
    id: str
    type: Literal["wording_improvement", "new_claim_requires_confirmation"]
    title: str
    suggestion: str
    source_evidence: str
    requires_user_confirmation: bool
    target_section: str = "summary"


class AnalysisFindingsGrouped(BaseModel):
    matched: list[AnalysisFindingResponse] = Field(default_factory=list)
    partial: list[AnalysisFindingResponse] = Field(default_factory=list)
    not_found_in_resume: list[AnalysisFindingResponse] = Field(default_factory=list)
    unclear: list[AnalysisFindingResponse] = Field(default_factory=list)


class AnalysisResultResponse(BaseModel):
    analysis_id: str
    resume_version_id: str
    status: Literal["queued", "running", "completed", "failed"]
    score: int | None
    confidence: float
    data_coverage: float
    insufficient_information: bool
    insufficient_reason: str | None = None
    score_version: str
    job_snapshot: dict[str, Any]
    dimensions: list[AnalysisDimensionResponse] = Field(default_factory=list)
    findings: AnalysisFindingsGrouped = Field(default_factory=AnalysisFindingsGrouped)
    keywords: KeywordsAnalysisResponse = Field(default_factory=KeywordsAnalysisResponse)
    recommendations: list[RecommendationItem] = Field(default_factory=list)
    recommendations_status: Literal["ok", "stub", "failed"] = "ok"
    recommendations_error: str | None = None
    created_at: datetime
    expires_at: datetime | None = None
