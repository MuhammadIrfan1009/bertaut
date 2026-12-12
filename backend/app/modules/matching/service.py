from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import status
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.core.logging import get_logger
from app.db.base import utc_now
from app.integrations.llm import get_llm_adapter
from app.modules.accounts.dependencies import Actor
from app.modules.matching.jd_parser import parse_job_description
from app.modules.matching.models import (
    Analysis,
    AnalysisDimension,
    AnalysisFinding,
    Skill,
)
from app.modules.matching.schemas import (
    AnalysisAcceptedResponse,
    AnalysisCreateRequest,
    AnalysisDimensionResponse,
    AnalysisFindingResponse,
    AnalysisFindingsGrouped,
    AnalysisResultResponse,
    KeywordsAnalysisResponse,
    RecommendationItem,
)
from app.modules.matching.scorer import score_resume_against_jd
from app.modules.resume.models import GuestSession, Resume, ResumeVersion
from app.modules.resume.schemas import StructuredResumeContent
from app.modules.tasks.models import AsyncTask

logger = get_logger(__name__)


def _validate_recommendations(
    raw_recs: list[dict[str, Any]],
    resume_plain_text: str,
) -> list[dict[str, Any]]:
    """Validate LLM recommendation items against schema and source-truth safeguards (§10.3 / B4)."""
    validated: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_recs):
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "")).strip()[:160]
        suggestion = str(item.get("suggestion", "")).strip()[:800]
        if not title or not suggestion:
            continue
        rec_type = item.get("type")
        if rec_type not in {"wording_improvement", "new_claim_requires_confirmation"}:
            rec_type = "new_claim_requires_confirmation"
        requires_conf = bool(item.get("requires_user_confirmation", rec_type == "new_claim_requires_confirmation"))
        if rec_type == "new_claim_requires_confirmation":
            requires_conf = True

        source_evidence = str(item.get("source_evidence", "")).strip()[:400]
        if not source_evidence:
            source_evidence = "Mengacu pada perbandingan struktur CV dan persyaratan JD."

        validated.append(
            RecommendationItem(
                id=str(item.get("id") or f"rec-{idx + 1}"),
                type=rec_type,
                title=title,
                suggestion=suggestion,
                source_evidence=source_evidence,
                requires_user_confirmation=requires_conf,
                target_section=str(item.get("target_section") or "summary")[:64],
            ).model_dump()
        )
    return validated


def _actor_owns_resume(actor: Actor, resume: Resume) -> bool:
    if actor.user is not None:
        return resume.owner_user_id == actor.user.id
    if actor.guest is not None:
        return resume.guest_session_id == actor.guest.id
    return False


def _actor_owns_analysis(actor: Actor, analysis: Analysis) -> bool:
    if actor.user is not None:
        return analysis.owner_user_id == actor.user.id
    if actor.guest is not None:
        return analysis.guest_session_id == actor.guest.id
    return False


def enqueue_analysis(
    db: Session,
    settings: Settings,
    guest: GuestSession,
    payload: AnalysisCreateRequest,
    idempotency_key: str | None = None,
) -> tuple[AnalysisAcceptedResponse, bool]:
    return enqueue_analysis_for_actor(
        db=db,
        settings=settings,
        actor=Actor(guest=guest),
        payload=payload,
        idempotency_key=idempotency_key,
    )


def enqueue_analysis_for_actor(
    db: Session,
    settings: Settings,
    actor: Actor,
    payload: AnalysisCreateRequest,
    idempotency_key: str | None = None,
) -> tuple[AnalysisAcceptedResponse, bool]:
    """Create analysis + task, or return existing one when idempotency_key matches."""
    version = db.get(ResumeVersion, payload.resume_version_id)
    if not version:
        raise AppError(
            code="RESUME_VERSION_NOT_FOUND",
            message="Versi resume tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    resume = db.get(Resume, version.resume_id)
    if not resume or resume.deleted_at is not None:
        raise AppError(
            code="RESUME_NOT_FOUND",
            message="Resume tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if not _actor_owns_resume(actor, resume):
        raise AppError(
            code="FORBIDDEN",
            message="Anda tidak memiliki akses ke versi resume ini.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if idempotency_key:
        q = db.query(Analysis).filter(Analysis.idempotency_key == idempotency_key)
        if actor.user is not None:
            q = q.filter(Analysis.owner_user_id == actor.user.id)
        else:
            assert actor.guest is not None
            q = q.filter(Analysis.guest_session_id == actor.guest.id)
        existing = q.order_by(Analysis.created_at.desc()).first()
        if existing:
            tq = db.query(AsyncTask)
            if actor.user is not None:
                tq = tq.filter(AsyncTask.owner_user_id == actor.user.id)
            else:
                assert actor.guest is not None
                tq = tq.filter(AsyncTask.owner_guest_session_id == actor.guest.id)
            existing_task = tq.order_by(AsyncTask.created_at.desc()).first()
            task_id = existing_task.id if existing_task else existing.id
            return (
                AnalysisAcceptedResponse(
                    analysis_id=existing.id,
                    task_id=task_id,
                    status=existing.status,  # type: ignore[arg-type]
                    status_url=f"{settings.api_v1_prefix}/analyses/{existing.id}",
                ),
                True,
            )

    expires_at = None
    if actor.guest is not None:
        expires_at = actor.guest.expires_at or (
            utc_now() + timedelta(hours=settings.guest_session_ttl_hours)
        )
    analysis = Analysis(
        owner_user_id=actor.user.id if actor.user else None,
        guest_session_id=actor.guest.id if actor.guest else None,
        resume_version_id=version.id,
        job_id=payload.job.job_id,
        job_snapshot=payload.job.model_dump(exclude={"description"}),
        input_jd_text=payload.job.description,
        locale=payload.locale,
        idempotency_key=idempotency_key,
        score_version=settings.score_version,
        status="queued",
        expires_at=expires_at,
    )
    db.add(analysis)
    db.flush()

    task = AsyncTask(
        task_type="analysis_run",
        owner_user_id=actor.user.id if actor.user else None,
        owner_guest_session_id=actor.guest.id if actor.guest else None,
        status="queued",
        progress=10,
        result_ref={"analysis_id": analysis.id},
    )
    db.add(task)
    db.commit()
    db.refresh(analysis)
    db.refresh(task)

    return (
        AnalysisAcceptedResponse(
            analysis_id=analysis.id,
            task_id=task.id,
            status="queued",
            status_url=f"{settings.api_v1_prefix}/analyses/{analysis.id}",
        ),
        False,
    )


def run_analysis_task(
    bind_engine,
    settings: Settings,
    analysis_id: str,
    task_id: str,
) -> None:
    SessionFactory = sessionmaker(bind=bind_engine, autoflush=False, autocommit=False)
    with SessionFactory() as db:
        analysis = db.get(Analysis, analysis_id)
        task = db.get(AsyncTask, task_id)
        if not analysis or not task:
            return
        try:
            analysis.status = "running"
            task.status = "running"
            task.progress = 35
            db.commit()

            version = db.get(ResumeVersion, analysis.resume_version_id)
            if not version:
                raise ValueError("ResumeVersion missing")

            resume_content = StructuredResumeContent(**version.structured_content)
            job_snap = analysis.job_snapshot or {}
            parsed_jd = parse_job_description(
                title=str(job_snap.get("title") or "Target Role"),
                description=analysis.input_jd_text or "",
                company=job_snap.get("company"),
                location=job_snap.get("location"),
                work_mode=job_snap.get("work_mode"),
                employment_type=job_snap.get("employment_type"),
                db=db,
            )

            skill_category_map = {
                s.canonical_name.lower(): s.category
                for s in db.query(Skill).filter(Skill.is_active.is_(True)).all()
            }

            scoring = score_resume_against_jd(
                resume_content=resume_content,
                resume_plain_text=version.plain_text or "",
                jd=parsed_jd,
                skill_category_map=skill_category_map,
            )

            analysis.score_numeric = scoring.score_numeric
            analysis.confidence_numeric = scoring.confidence_numeric
            analysis.data_coverage = scoring.data_coverage
            analysis.insufficient_information = scoring.insufficient_information
            analysis.insufficient_reason = scoring.insufficient_reason
            analysis.keywords_analysis = KeywordsAnalysisResponse(
                required=scoring.required_keywords,
                preferred=scoring.preferred_keywords,
            ).model_dump()

            for dim in scoring.dimensions:
                db.add(
                    AnalysisDimension(
                        analysis_id=analysis.id,
                        dimension=dim.dimension,
                        weight=dim.weight,
                        score=dim.score,
                        evidence=dim.evidence,
                        explanation=dim.explanation,
                    )
                )

            grouped_for_llm: dict[str, list[dict[str, Any]]] = {
                "matched": [],
                "partial": [],
                "not_found_in_resume": [],
                "unclear": [],
            }
            for f in scoring.findings:
                db.add(
                    AnalysisFinding(
                        analysis_id=analysis.id,
                        finding_type=f.finding_type,
                        label=f.label,
                        status=f.status,
                        evidence_text=f.evidence_text,
                        source_reference=f.source_reference,
                    )
                )
                grouped_for_llm[f.status].append(
                    {
                        "label": f.label,
                        "finding_type": f.finding_type,
                        "evidence_text": f.evidence_text,
                        "source_reference": (
                            f.source_reference.get("section") if f.source_reference else None
                        ),
                    }
                )

            # Grounded LLM recommendations (B4 boundary: explain only, never alter score or invent claims)
            llm = get_llm_adapter(settings)
            llm_out = llm.complete_json(
                system_instruction=(
                    "You are bertaut career analyst. Explain findings in Indonesian. "
                    "Never change numeric scores. Distinguish wording_improvement from "
                    "new_claim_requires_confirmation. Never invent skills or metrics."
                ),
                untrusted_payload={
                    "task": "explain_analysis",
                    "score": scoring.score_numeric,
                    "insufficient_information": scoring.insufficient_information,
                    "findings": grouped_for_llm,
                },
                schema_hint=(
                    '{"recommendations": [{"id": "str", "type": "wording_improvement|new_claim_requires_confirmation", '
                    '"title": "str", "suggestion": "str", "source_evidence": "str", '
                    '"requires_user_confirmation": true, "target_section": "str"}]}'
                ),
            )
            raw_recs = llm_out.get("recommendations", []) if isinstance(llm_out, dict) else []
            analysis.recommendations = _validate_recommendations(
                raw_recs, version.plain_text or ""
            )

            analysis.status = "completed"
            task.status = "completed"
            task.progress = 100
            task.result_ref = {"analysis_id": analysis.id}
            db.commit()
        except Exception as exc:
            logger.exception(
                "Analysis task failed",
                extra={"extra_fields": {"analysis_id": analysis_id, "error_type": type(exc).__name__}},
            )
            analysis.status = "failed"
            task.status = "failed"
            task.progress = 100
            task.error_payload = {
                "code": "ANALYSIS_FAILED",
                "message": "Gagal menjalankan analisis kecocokan.",
                "details": None,
            }
            db.commit()


def get_owned_analysis_for_actor_or_raise(
    db: Session,
    analysis_id: str,
    actor: Actor,
) -> Analysis:
    analysis = db.get(Analysis, analysis_id)
    if not analysis:
        raise AppError(
            code="ANALYSIS_NOT_FOUND",
            message="Hasil analisis tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if not _actor_owns_analysis(actor, analysis):
        raise AppError(
            code="FORBIDDEN",
            message="Anda tidak memiliki akses ke hasil analisis ini.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if analysis.expires_at and analysis.expires_at <= utc_now():
        raise AppError(
            code="ANALYSIS_EXPIRED",
            message="Hasil analisis sesi tamu sudah kedaluwarsa.",
            status_code=status.HTTP_410_GONE,
        )
    return analysis


def get_owned_analysis_or_raise(
    db: Session,
    analysis_id: str,
    guest: GuestSession,
) -> Analysis:
    return get_owned_analysis_for_actor_or_raise(db, analysis_id, Actor(guest=guest))


def analysis_to_response(analysis: Analysis) -> AnalysisResultResponse:
    grouped = AnalysisFindingsGrouped()
    for f in analysis.findings:
        item = AnalysisFindingResponse(
            id=f.id,
            finding_type=f.finding_type,
            label=f.label,
            status=f.status,  # type: ignore[arg-type]
            evidence_text=f.evidence_text,
            source_reference=f.source_reference,
        )
        if f.status == "matched":
            grouped.matched.append(item)
        elif f.status == "partial":
            grouped.partial.append(item)
        elif f.status == "not_found_in_resume":
            grouped.not_found_in_resume.append(item)
        else:
            grouped.unclear.append(item)

    dims = [
        AnalysisDimensionResponse(
            name=d.dimension,
            weight=d.weight,
            score=d.score,
            evidence=d.evidence,
            explanation=d.explanation,
        )
        for d in analysis.dimensions
    ]

    kw = KeywordsAnalysisResponse(**(analysis.keywords_analysis or {}))
    recs = [RecommendationItem(**r) for r in (analysis.recommendations or [])]

    return AnalysisResultResponse(
        analysis_id=analysis.id,
        resume_version_id=analysis.resume_version_id,
        status=analysis.status,  # type: ignore[arg-type]
        score=analysis.score_numeric,
        confidence=analysis.confidence_numeric,
        data_coverage=analysis.data_coverage,
        insufficient_information=analysis.insufficient_information,
        insufficient_reason=analysis.insufficient_reason,
        score_version=analysis.score_version,
        job_snapshot=analysis.job_snapshot,
        dimensions=dims,
        findings=grouped,
        keywords=kw,
        recommendations=recs,
        created_at=analysis.created_at,
        expires_at=analysis.expires_at,
    )
