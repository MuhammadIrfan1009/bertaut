from __future__ import annotations

from datetime import timedelta
from urllib.parse import quote_plus

from fastapi import status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.logging import get_logger
from app.db.base import is_valid_uuid, utc_now
from app.modules.accounts.dependencies import Actor
from app.modules.jobs.adapter import (
    JobProviderAdapter,
    MockIndonesiaJobProvider,
    NormalizedJobPayload,
    ProviderUnavailableError,
)
from app.modules.jobs.models import Job, JobProvider, JobRequirement
from app.modules.jobs.schemas import (
    ExternalSearchLink,
    JobDetailOut,
    JobListResponse,
    JobProviderInfo,
    JobRequirementOut,
    JobSummaryOut,
)
from app.modules.matching.jd_parser import parse_job_description
from app.modules.matching.models import Skill

logger = get_logger(__name__)

STALE_AFTER_DAYS = 45


def get_default_job_adapter() -> JobProviderAdapter:
    return MockIndonesiaJobProvider()


def _is_job_stale(job: Job) -> bool:
    now = utc_now()
    if job.status in {"stale", "expired"}:
        return True
    if job.expires_at and job.expires_at <= now:
        return True
    if job.published_at and job.published_at <= now - timedelta(days=STALE_AFTER_DAYS):
        return True
    return False


def _sync_job_requirements(db: Session, job: Job) -> None:
    db.query(JobRequirement).filter(JobRequirement.job_id == job.id).delete(
        synchronize_session=False
    )
    parsed = parse_job_description(
        title=job.title,
        description=job.description_text,
        company=job.company_name,
        location=job.location,
        work_mode=job.work_mode,
        employment_type=job.employment_type,
        db=db,
    )
    skill_map = {
        s.canonical_name.lower(): s.id
        for s in db.query(Skill).filter(Skill.is_active.is_(True)).all()
    }
    for req in parsed.required_skills:
        db.add(
            JobRequirement(
                job_id=job.id,
                requirement_type="required_skill",
                text=req.canonical_name,
                normalized_skill_id=skill_map.get(req.canonical_name.lower()),
                importance="required",
                evidence_span={"span": req.evidence_span},
            )
        )
    for pref in parsed.preferred_skills:
        db.add(
            JobRequirement(
                job_id=job.id,
                requirement_type="preferred_skill",
                text=pref.canonical_name,
                normalized_skill_id=skill_map.get(pref.canonical_name.lower()),
                importance="preferred",
                evidence_span={"span": pref.evidence_span},
            )
        )
    for edu in parsed.education_requirements:
        db.add(
            JobRequirement(
                job_id=job.id,
                requirement_type="education",
                text=edu,
                importance="required",
                evidence_span={},
            )
        )


def _find_duplicate_job(
    db: Session,
    provider_id: str,
    normalized: NormalizedJobPayload,
) -> Job | None:
    # 1. Exact provider + external_job_id
    by_ext = (
        db.query(Job)
        .filter(
            Job.provider_id == provider_id,
            Job.external_job_id == normalized.external_job_id,
        )
        .one_or_none()
    )
    if by_ext:
        return by_ext

    # 2. Normalized canonical URL
    by_url = db.query(Job).filter(Job.canonical_url == normalized.canonical_url).first()
    if by_url:
        return by_url

    # 3. Title + company + location heuristic
    candidates = (
        db.query(Job)
        .filter(
            Job.title.ilike(normalized.title),
            Job.company_name.ilike(normalized.company_name),
        )
        .all()
    )
    norm_loc = (normalized.location or "").strip().lower()
    for c in candidates:
        if (c.location or "").strip().lower() == norm_loc:
            return c
    return None


def ingest_jobs_from_adapter(
    db: Session,
    adapter: JobProviderAdapter,
    filters: dict | None = None,
) -> tuple[int, str, str | None]:
    provider = (
        db.query(JobProvider).filter(JobProvider.adapter_key == adapter.adapter_key).one_or_none()
    )
    if not provider:
        provider = JobProvider(
            name=adapter.provider_name,
            adapter_key=adapter.adapter_key,
            terms_url=adapter.terms_url,
            api_base_url=adapter.api_base_url,
            enabled=True,
            retention_policy={"stale_after_days": STALE_AFTER_DAYS},
        )
        db.add(provider)
        db.flush()

    if not provider.enabled:
        return 0, "degraded", "Provider lowongan sedang dinonaktifkan."

    try:
        raw_items = adapter.search_jobs(filters)
    except ProviderUnavailableError as exc:
        logger.warning(
            "Job provider unavailable",
            extra={"extra_fields": {"adapter_key": adapter.adapter_key}},
        )
        return 0, "degraded", str(exc)

    now = utc_now()
    upserted = 0
    for raw in raw_items:
        norm = adapter.normalize_job(raw)
        existing = _find_duplicate_job(db, provider.id, norm)
        computed_status = (
            "stale"
            if (norm.expires_at and norm.expires_at <= now)
            or (norm.published_at and norm.published_at <= now - timedelta(days=STALE_AFTER_DAYS))
            else "active"
        )
        if existing:
            existing.last_seen_at = now
            existing.expires_at = norm.expires_at
            existing.status = computed_status
            existing.description_text = norm.description_text
            existing.salary_min = norm.salary_min
            existing.salary_max = norm.salary_max
            existing.currency = norm.currency
            _sync_job_requirements(db, existing)
        else:
            job = Job(
                provider_id=provider.id,
                external_job_id=norm.external_job_id,
                canonical_url=norm.canonical_url,
                title=norm.title,
                company_name=norm.company_name,
                location=norm.location,
                work_mode=norm.work_mode,
                employment_type=norm.employment_type,
                salary_min=norm.salary_min,
                salary_max=norm.salary_max,
                currency=norm.currency,
                description_text=norm.description_text,
                published_at=norm.published_at,
                fetched_at=now,
                last_seen_at=now,
                expires_at=norm.expires_at,
                status=computed_status,
            )
            db.add(job)
            db.flush()
            _sync_job_requirements(db, job)
        upserted += 1

    db.commit()
    return upserted, "ok", None


def _job_to_summary(job: Job) -> JobSummaryOut:
    return JobSummaryOut(
        job_id=job.id,
        title=job.title,
        company_name=job.company_name,
        location=job.location,
        work_mode=job.work_mode,
        employment_type=job.employment_type,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        currency=job.currency,
        published_at=job.published_at,
        fetched_at=job.fetched_at,
        last_seen_at=job.last_seen_at,
        expires_at=job.expires_at,
        status=job.status,
        is_stale=_is_job_stale(job),
        canonical_url=job.canonical_url,
        provider=JobProviderInfo(
            name=job.provider.name,
            adapter_key=job.provider.adapter_key,
            terms_url=job.provider.terms_url,
        ),
    )


def _job_to_detail(job: Job) -> JobDetailOut:
    summary = _job_to_summary(job)
    return JobDetailOut(
        **summary.model_dump(),
        description_text=job.description_text,
        requirements=[
            JobRequirementOut(
                requirement_type=r.requirement_type,
                text=r.text,
                importance=r.importance,
            )
            for r in job.requirements
        ],
    )


def _build_external_search_links(q: str | None, location: str | None) -> list[ExternalSearchLink]:
    query_str = " ".join(part for part in [q or "", location or ""] if part).strip() or "software engineer indonesia"
    encoded = quote_plus(query_str)
    return [
        ExternalSearchLink(
            label="Cari di LinkedIn Jobs",
            url=f"https://www.linkedin.com/jobs/search/?keywords={encoded}",
        ),
        ExternalSearchLink(
            label="Cari di Kalibrr",
            url=f"https://www.kalibrr.com/job-board/te/{encoded}",
        ),
        ExternalSearchLink(
            label="Cari di Glints Indonesia",
            url=f"https://glints.com/id/opportunities/jobs/explore?keyword={encoded}",
        ),
    ]


def search_indexed_jobs(
    db: Session,
    *,
    q: str | None = None,
    location: str | None = None,
    work_mode: str | None = None,
    employment_type: str | None = None,
    include_stale: bool = False,
    page: int = 1,
    limit: int = 12,
    sync: bool = False,
    adapter: JobProviderAdapter | None = None,
) -> JobListResponse:
    provider_status = "ok"
    provider_message: str | None = None

    has_any_jobs = db.query(Job.id).first() is not None
    if sync or not has_any_jobs:
        active_adapter = adapter or get_default_job_adapter()
        _, provider_status, provider_message = ingest_jobs_from_adapter(db, active_adapter)

    query = db.query(Job)
    if not include_stale:
        query = query.filter(Job.status == "active")
    if q and q.strip():
        q_clean = q.strip()
        like = f"%{q_clean}%"
        conditions = [
            Job.title.ilike(like),
            Job.company_name.ilike(like),
            Job.description_text.ilike(like),
        ]
        bind = db.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            fts_doc = func.to_tsvector(
                "simple",
                func.coalesce(Job.title, "")
                + " "
                + func.coalesce(Job.company_name, "")
                + " "
                + func.coalesce(Job.description_text, ""),
            )
            conditions.append(fts_doc.op("@@")(func.plainto_tsquery("simple", q_clean)))
        query = query.filter(or_(*conditions))
    if location and location.strip():
        query = query.filter(Job.location.ilike(f"%{location.strip()}%"))
    if work_mode and work_mode.strip():
        query = query.filter(Job.work_mode == work_mode.strip().lower())
    if employment_type and employment_type.strip():
        query = query.filter(Job.employment_type == employment_type.strip().lower())

    total = query.count()
    offset = (page - 1) * limit
    rows = (
        query.order_by(Job.published_at.desc(), Job.fetched_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return JobListResponse(
        items=[_job_to_summary(row) for row in rows],
        total=total,
        page=page,
        limit=limit,
        has_next=(offset + len(rows)) < total,
        provider_status=provider_status,  # type: ignore[arg-type]
        provider_message=provider_message,
        external_search_links=_build_external_search_links(q, location),
    )


def get_job_detail(db: Session, job_id: str) -> JobDetailOut:
    job = db.get(Job, job_id) if is_valid_uuid(job_id) else None
    if not job:
        raise AppError(
            code="JOB_NOT_FOUND",
            message="Lowongan tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return _job_to_detail(job)


def resolve_resume_version_for_actor(
    db: Session,
    actor: Actor,
    resume_version_id: str | None,
    resume_id: str | None,
) -> str:
    from app.modules.resume.models import Resume, ResumeVersion

    if resume_version_id:
        version = db.get(ResumeVersion, resume_version_id) if is_valid_uuid(resume_version_id) else None
        if not version:
            raise AppError(
                code="RESUME_VERSION_NOT_FOUND",
                message="Versi CV tidak ditemukan.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        resume = db.get(Resume, version.resume_id)
        if not resume or resume.deleted_at is not None:
            raise AppError(
                code="RESUME_NOT_FOUND",
                message="CV tidak ditemukan.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if not _actor_owns_resume(actor, resume):
            raise AppError(
                code="FORBIDDEN",
                message="Anda tidak memiliki akses ke CV ini.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return version.id

    if resume_id:
        resume = db.get(Resume, resume_id) if is_valid_uuid(resume_id) else None
        if not resume or resume.deleted_at is not None:
            raise AppError(
                code="RESUME_NOT_FOUND",
                message="CV tidak ditemukan.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if not _actor_owns_resume(actor, resume):
            raise AppError(
                code="FORBIDDEN",
                message="Anda tidak memiliki akses ke CV ini.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if not resume.active_version_id:
            raise AppError(
                code="RESUME_NOT_PARSED",
                message="CV ini belum memiliki versi terstruktur. Silakan review atau isi manual dulu.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return resume.active_version_id

    # Otherwise pick latest active resume owned by actor
    query = db.query(Resume).filter(Resume.deleted_at.is_(None), Resume.active_version_id.isnot(None))
    if actor.user is not None:
        query = query.filter(Resume.owner_user_id == actor.user.id)
    elif actor.guest is not None:
        query = query.filter(Resume.guest_session_id == actor.guest.id)
    latest_resume = query.order_by(Resume.created_at.desc()).first()
    if not latest_resume or not latest_resume.active_version_id:
        raise AppError(
            code="NO_ACTIVE_RESUME",
            message="Belum ada CV aktif. Unggah atau buat CV terlebih dahulu sebelum mencocokkan lowongan.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return latest_resume.active_version_id


def _actor_owns_resume(actor: Actor, resume) -> bool:
    if actor.user is not None:
        return resume.owner_user_id == actor.user.id
    if actor.guest is not None:
        return resume.guest_session_id == actor.guest.id
    return False
