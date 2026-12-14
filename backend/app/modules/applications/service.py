from __future__ import annotations

from fastapi import status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.base import is_valid_uuid
from app.modules.applications.models import Application, SavedJob, User
from app.modules.applications.schemas import (
    ApplicationCreateRequest,
    ApplicationListResponse,
    ApplicationOut,
    ApplicationUpdateRequest,
    SavedJobListResponse,
    SavedJobOut,
)
from app.modules.jobs.models import Job
from app.modules.jobs.service import _is_job_stale


def save_job_for_user(db: Session, user: User, job_id: str) -> SavedJobOut:
    job = db.get(Job, job_id) if is_valid_uuid(job_id) else None
    if not job:
        raise AppError(
            code="JOB_NOT_FOUND",
            message="Lowongan tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    existing = (
        db.query(SavedJob)
        .filter(SavedJob.user_id == user.id, SavedJob.job_id == job.id)
        .one_or_none()
    )
    if existing:
        saved = existing
    else:
        saved = SavedJob(user_id=user.id, job_id=job.id)
        db.add(saved)
        db.commit()
        db.refresh(saved)

    return SavedJobOut(
        saved_job_id=saved.id,
        job_id=job.id,
        title=job.title,
        company_name=job.company_name,
        location=job.location,
        work_mode=job.work_mode,
        canonical_url=job.canonical_url,
        is_stale=_is_job_stale(job),
        saved_at=saved.saved_at,
    )


def unsave_job_for_user(db: Session, user: User, job_id: str) -> None:
    saved = (
        db.query(SavedJob)
        .filter(SavedJob.user_id == user.id, SavedJob.job_id == job_id)
        .one_or_none()
    )
    if saved:
        db.delete(saved)
        db.commit()


def list_saved_jobs(db: Session, user: User) -> SavedJobListResponse:
    rows = (
        db.query(SavedJob, Job)
        .join(Job, SavedJob.job_id == Job.id)
        .filter(SavedJob.user_id == user.id)
        .order_by(SavedJob.saved_at.desc())
        .all()
    )
    return SavedJobListResponse(
        items=[
            SavedJobOut(
                saved_job_id=saved.id,
                job_id=job.id,
                title=job.title,
                company_name=job.company_name,
                location=job.location,
                work_mode=job.work_mode,
                canonical_url=job.canonical_url,
                is_stale=_is_job_stale(job),
                saved_at=saved.saved_at,
            )
            for saved, job in rows
        ]
    )


def _app_to_out(app_row: Application) -> ApplicationOut:
    return ApplicationOut(
        application_id=app_row.id,
        job_id=app_row.job_id,
        external_url=app_row.external_url,
        company_snapshot=app_row.company_snapshot,
        role_snapshot=app_row.role_snapshot,
        status=app_row.status,  # type: ignore[arg-type]
        applied_at=app_row.applied_at,
        follow_up_at=app_row.follow_up_at,
        notes=app_row.notes,
        created_at=app_row.created_at,
        updated_at=app_row.updated_at,
    )


def list_applications(
    db: Session, user: User, status_filter: str | None = None
) -> ApplicationListResponse:
    q = db.query(Application).filter(Application.user_id == user.id)
    if status_filter:
        q = q.filter(Application.status == status_filter)
    rows = q.order_by(Application.updated_at.desc()).all()
    return ApplicationListResponse(items=[_app_to_out(r) for r in rows])


def create_application(
    db: Session, user: User, payload: ApplicationCreateRequest
) -> ApplicationOut:
    company = (payload.company_snapshot or "").strip()
    role = (payload.role_snapshot or "").strip()
    external_url = payload.external_url

    if payload.job_id:
        job = db.get(Job, payload.job_id)
        if not job:
            raise AppError(
                code="JOB_NOT_FOUND",
                message="Lowongan referensi tidak ditemukan.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        company = company or job.company_name
        role = role or job.title
        external_url = external_url or job.canonical_url

    if not company or not role:
        raise AppError(
            code="VALIDATION_ERROR",
            message="Nama perusahaan dan judul posisi wajib diisi.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    app_row = Application(
        user_id=user.id,
        job_id=payload.job_id,
        external_url=external_url,
        company_snapshot=company,
        role_snapshot=role,
        status=payload.status,
        applied_at=payload.applied_at,
        follow_up_at=payload.follow_up_at,
        notes=payload.notes,
    )
    db.add(app_row)
    db.commit()
    db.refresh(app_row)
    return _app_to_out(app_row)


def update_application(
    db: Session,
    user: User,
    application_id: str,
    payload: ApplicationUpdateRequest,
) -> ApplicationOut:
    app_row = db.get(Application, application_id) if is_valid_uuid(application_id) else None
    if not app_row:
        raise AppError(
            code="APPLICATION_NOT_FOUND",
            message="Catatan lamaran tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if app_row.user_id != user.id:
        raise AppError(
            code="FORBIDDEN",
            message="Anda tidak memiliki akses ke catatan lamaran ini.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if payload.status is not None:
        app_row.status = payload.status
    if payload.applied_at is not None:
        app_row.applied_at = payload.applied_at
    if payload.follow_up_at is not None:
        app_row.follow_up_at = payload.follow_up_at
    if payload.notes is not None:
        app_row.notes = payload.notes

    db.commit()
    db.refresh(app_row)
    return _app_to_out(app_row)


def delete_application(db: Session, user: User, application_id: str) -> None:
    app_row = db.get(Application, application_id) if is_valid_uuid(application_id) else None
    if not app_row:
        raise AppError(
            code="APPLICATION_NOT_FOUND",
            message="Catatan lamaran tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if app_row.user_id != user.id:
        raise AppError(
            code="FORBIDDEN",
            message="Anda tidak memiliki akses ke catatan lamaran ini.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    db.delete(app_row)
    db.commit()
