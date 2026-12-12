from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.modules.accounts.dependencies import Actor, get_current_actor
from app.modules.jobs.models import Job
from app.modules.jobs.schemas import JobDetailOut, JobListResponse, JobMatchRequest
from app.modules.jobs.service import (
    get_job_detail,
    resolve_resume_version_for_actor,
    search_indexed_jobs,
)
from app.modules.matching.schemas import (
    AnalysisAcceptedResponse,
    AnalysisCreateRequest,
    JobDescriptionInput,
)
from app.modules.matching.service import enqueue_analysis_for_actor, run_analysis_task

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=JobListResponse)
def get_jobs(
    q: str | None = Query(default=None, max_length=120),
    location: str | None = Query(default=None, max_length=120),
    work_mode: str | None = Query(default=None, max_length=32),
    employment_type: str | None = Query(default=None, max_length=32),
    include_stale: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=12, ge=1, le=50),
    sync: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> JobListResponse:
    return search_indexed_jobs(
        db,
        q=q,
        location=location,
        work_mode=work_mode,
        employment_type=employment_type,
        include_stale=include_stale,
        page=page,
        limit=limit,
        sync=sync,
    )


@router.get("/{job_id}", response_model=JobDetailOut)
def get_job(
    job_id: str,
    db: Session = Depends(get_db),
) -> JobDetailOut:
    return get_job_detail(db, job_id)


@router.post(
    "/{job_id}/match",
    response_model=AnalysisAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def post_match_job(
    job_id: str,
    payload: JobMatchRequest,
    background_tasks: BackgroundTasks,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnalysisAcceptedResponse:
    job = db.get(Job, job_id)
    if not job:
        from app.core.errors import AppError

        raise AppError(
            code="JOB_NOT_FOUND",
            message="Lowongan tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    version_id = resolve_resume_version_for_actor(
        db=db,
        actor=actor,
        resume_version_id=payload.resume_version_id,
        resume_id=payload.resume_id,
    )
    analysis_req = AnalysisCreateRequest(
        resume_version_id=version_id,
        job=JobDescriptionInput(
            source="indexed_job",
            job_id=job.id,
            title=job.title,
            company=job.company_name,
            location=job.location,
            work_mode=job.work_mode,
            employment_type=job.employment_type,
            description=job.description_text,
        ),
        locale=payload.locale,
    )
    accepted, already_exists = enqueue_analysis_for_actor(
        db=db,
        settings=settings,
        actor=actor,
        payload=analysis_req,
        idempotency_key=None,
    )
    if not already_exists:
        background_tasks.add_task(
            run_analysis_task,
            db.get_bind(),
            settings,
            accepted.analysis_id,
            accepted.task_id,
        )
    return accepted
