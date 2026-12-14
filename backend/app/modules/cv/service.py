from __future__ import annotations

import hashlib
import hmac
import time
from datetime import datetime, timezone

from fastapi import status
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.core.logging import get_logger
from app.db.base import is_valid_uuid
from app.integrations.storage import get_storage
from app.modules.accounts.dependencies import Actor
from app.modules.cv.models import CVDocument, CVTemplate
from app.modules.cv.pdf_builder import build_cv_pdf_bytes, detect_layout_warnings
from app.modules.cv.schemas import (
    CVContactInfo,
    CVDocumentCreateRequest,
    CVDocumentListResponse,
    CVDocumentOut,
    CVDocumentUpdateRequest,
    CVEducationItem,
    CVExperienceItem,
    CVExportAcceptedResponse,
    CVExportDownloadResponse,
    CVOptimizeDiffItem,
    CVOptimizeRequest,
    CVOptimizeResponse,
    CVStructuredContent,
    CVTailorRequest,
    CVTemplateListResponse,
    CVTemplateOut,
)
from app.modules.jobs.models import Job
from app.modules.matching.jd_parser import parse_job_description
from app.modules.resume.models import Resume, ResumeVersion
from app.modules.resume.schemas import StructuredResumeContent
from app.modules.tasks.models import AsyncTask

logger = get_logger(__name__)

GUEST_CV_DOCUMENT_LIMIT = 2


def _sign_cv_export(doc_id: str, expires_epoch: int, secret_key: str) -> str:
    payload = f"cv:{doc_id}:{expires_epoch}".encode()
    return hmac.new(secret_key.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def _verify_cv_export(doc_id: str, expires_epoch: int, sig: str, secret_key: str) -> bool:
    if int(time.time()) > expires_epoch:
        return False
    expected = _sign_cv_export(doc_id, expires_epoch, secret_key)
    return hmac.compare_digest(expected, sig)


def _actor_owns_cv(actor: Actor, doc: CVDocument) -> bool:
    if actor.user is not None:
        return doc.owner_user_id == actor.user.id
    if actor.guest is not None:
        return doc.guest_session_id == actor.guest.id
    return False


def get_owned_cv_or_raise(db: Session, doc_id: str, actor: Actor) -> CVDocument:
    doc = db.get(CVDocument, doc_id) if is_valid_uuid(doc_id) else None
    if not doc:
        raise AppError(
            code="CV_DOCUMENT_NOT_FOUND",
            message="Dokumen CV tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if not _actor_owns_cv(actor, doc):
        raise AppError(
            code="FORBIDDEN",
            message="Anda tidak memiliki akses ke dokumen CV ini.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return doc


def _doc_to_out(doc: CVDocument) -> CVDocumentOut:
    return CVDocumentOut(
        document_id=doc.id,
        title=doc.title,
        source_resume_id=doc.source_resume_id,
        target_job_id=doc.target_job_id,
        template_id=doc.template_id,
        template_slug=doc.template.slug if doc.template else None,
        version_no=doc.version_no,
        status=doc.status,
        content=CVStructuredContent(**doc.content),
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def list_cv_templates(db: Session) -> CVTemplateListResponse:
    rows = db.query(CVTemplate).filter(CVTemplate.is_active.is_(True)).all()
    return CVTemplateListResponse(
        items=[
            CVTemplateOut(
                template_id=r.id,
                name=r.name,
                slug=r.slug,
                layout_config=r.layout_config,
            )
            for r in rows
        ]
    )


def _content_from_resume(db: Session, resume: Resume, actor: Actor) -> CVStructuredContent:
    if actor.user and resume.owner_user_id != actor.user.id:
        raise AppError(
            code="FORBIDDEN",
            message="Anda tidak memiliki akses ke resume sumber.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if actor.guest and resume.guest_session_id != actor.guest.id:
        raise AppError(
            code="FORBIDDEN",
            message="Anda tidak memiliki akses ke resume sumber.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if not resume.active_version_id:
        return CVStructuredContent(
            contact=CVContactInfo(
                full_name=actor.user.display_name if actor.user else "",
                email=actor.user.email if actor.user else None,
            )
        )
    ver = db.get(ResumeVersion, resume.active_version_id)
    if not ver:
        return CVStructuredContent()

    parsed = StructuredResumeContent(**ver.structured_content)
    return CVStructuredContent(
        contact=CVContactInfo(
            full_name=actor.user.display_name if actor.user else "",
            email=actor.user.email if actor.user else None,
            location=parsed.location,
        ),
        headline=parsed.headline or "",
        summary=parsed.summary or "",
        skills=[s.name for s in parsed.skills],
        experience=[
            CVExperienceItem(
                role_title=e.role_title,
                company=e.company,
                location=e.location,
                start_date=e.start_date,
                end_date=e.end_date,
                is_current=e.is_current,
                description=e.description,
                achievements=e.achievements,
            )
            for e in parsed.experiences
        ],
        education=[
            CVEducationItem(
                institution=ed.institution,
                degree=ed.degree,
                field=ed.field,
                start_date=ed.start_date,
                end_date=ed.end_date,
            )
            for ed in parsed.educations
        ],
        certifications=parsed.certifications,
        languages=parsed.languages,
    )


def create_cv_document(
    db: Session,
    actor: Actor,
    payload: CVDocumentCreateRequest,
) -> CVDocumentOut:
    if actor.guest is not None:
        guest_count = (
            db.query(CVDocument)
            .filter(CVDocument.guest_session_id == actor.guest.id)
            .count()
        )
        if guest_count >= GUEST_CV_DOCUMENT_LIMIT:
            raise AppError(
                code="GUEST_STUDIO_LIMIT_REACHED",
                message=(
                    "Sesi tamu dibatasi maksimal 2 dokumen CV Studio. "
                    "Buat akun gratis untuk menyimpan dan mengelola lebih banyak CV."
                ),
                status_code=status.HTTP_403_FORBIDDEN,
            )

    template_id = payload.template_id
    if not template_id:
        default_tpl = db.query(CVTemplate).filter(CVTemplate.is_active.is_(True)).first()
        template_id = default_tpl.id if default_tpl else None

    content = payload.content
    if content is None and payload.source_resume_id:
        resume = db.get(Resume, payload.source_resume_id)
        if not resume or resume.deleted_at is not None:
            raise AppError(
                code="RESUME_NOT_FOUND",
                message="Resume sumber tidak ditemukan.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        content = _content_from_resume(db, resume, actor)
    elif content is None:
        content = CVStructuredContent(
            contact=CVContactInfo(
                full_name=actor.user.display_name if actor.user else "",
                email=actor.user.email if actor.user else None,
            )
        )

    doc = CVDocument(
        owner_user_id=actor.user.id if actor.user else None,
        guest_session_id=actor.guest.id if actor.guest else None,
        source_resume_id=payload.source_resume_id,
        target_job_id=payload.target_job_id,
        template_id=template_id,
        title=payload.title.strip(),
        content=content.model_dump(),
        version_no=1,
        status="draft",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return _doc_to_out(doc)


def list_cv_documents(db: Session, actor: Actor) -> CVDocumentListResponse:
    q = db.query(CVDocument)
    if actor.user is not None:
        q = q.filter(CVDocument.owner_user_id == actor.user.id)
    else:
        assert actor.guest is not None
        q = q.filter(CVDocument.guest_session_id == actor.guest.id)
    rows = q.order_by(CVDocument.updated_at.desc()).all()
    return CVDocumentListResponse(items=[_doc_to_out(r) for r in rows])


def update_cv_document(
    db: Session,
    actor: Actor,
    doc_id: str,
    payload: CVDocumentUpdateRequest,
) -> CVDocumentOut:
    doc = get_owned_cv_or_raise(db, doc_id, actor)
    if payload.title is not None:
        doc.title = payload.title.strip()
    if payload.template_id is not None:
        tpl = db.get(CVTemplate, payload.template_id)
        if not tpl:
            raise AppError(
                code="TEMPLATE_NOT_FOUND",
                message="Template CV tidak ditemukan.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        doc.template_id = tpl.id
    if payload.status is not None:
        doc.status = payload.status
    if payload.content is not None:
        doc.content = payload.content.model_dump()
        doc.version_no += 1

    db.commit()
    db.refresh(doc)
    return _doc_to_out(doc)


def tailor_cv_document(
    db: Session,
    actor: Actor,
    doc_id: str,
    payload: CVTailorRequest,
) -> CVDocumentOut:
    source = get_owned_cv_or_raise(db, doc_id, actor)
    target_title = payload.title
    if not target_title and payload.target_job_id:
        job = db.get(Job, payload.target_job_id)
        if job:
            target_title = f"{source.title} — {job.title}"
    target_title = (target_title or f"{source.title} (Tailored)").strip()[:255]

    copy_doc = CVDocument(
        owner_user_id=actor.user.id if actor.user else None,
        guest_session_id=actor.guest.id if actor.guest else None,
        source_resume_id=source.source_resume_id,
        target_job_id=payload.target_job_id or source.target_job_id,
        template_id=source.template_id,
        title=target_title,
        content=dict(source.content),
        version_no=1,
        status="tailored",
    )
    db.add(copy_doc)
    db.commit()
    db.refresh(copy_doc)
    return _doc_to_out(copy_doc)


def optimize_cv_document(
    db: Session,
    actor: Actor,
    doc_id: str,
    payload: CVOptimizeRequest,
) -> CVOptimizeResponse:
    """Generate section diffs grounded in user facts without mutating the saved CV."""
    doc = get_owned_cv_or_raise(db, doc_id, actor)
    content = CVStructuredContent(**doc.content)

    job_title = payload.job_title
    job_desc = payload.job_description
    target_job_id = payload.target_job_id or doc.target_job_id
    if target_job_id and (not job_desc or not job_title):
        job = db.get(Job, target_job_id)
        if job:
            job_title = job_title or job.title
            job_desc = job_desc or job.description_text

    if not job_desc or len(job_desc.strip()) < 15:
        raise AppError(
            code="TARGET_JOB_REQUIRED",
            message="Mohon pilih lowongan target atau tempel deskripsi pekerjaan untuk optimasi.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    parsed_jd = parse_job_description(
        title=job_title or "Target Role",
        description=job_desc,
        company=None,
        location=None,
        work_mode=None,
        employment_type=None,
        db=db,
    )

    suggestions: list[CVOptimizeDiffItem] = []
    cv_skills_lower = {s.lower() for s in content.skills}
    matched_req_skills = [
        req.canonical_name
        for req in parsed_jd.required_skills
        if req.canonical_name.lower() in cv_skills_lower
    ]
    missing_req_skills = [
        req.canonical_name
        for req in parsed_jd.required_skills
        if req.canonical_name.lower() not in cv_skills_lower
    ]

    # 1. Grounded summary wording suggestion (only citing skills already in CV)
    if matched_req_skills:
        before_sum = content.summary.strip() or "(Belum ada ringkasan)"
        skills_phrase = ", ".join(matched_req_skills[:4])
        role_label = job_title or parsed_jd.title
        after_sum = (
            f"Berpengalaman dalam {skills_phrase} yang relevan untuk peran {role_label}. "
            + (content.summary.strip() if content.summary.strip() else "")
        ).strip()
        if after_sum != before_sum:
            suggestions.append(
                CVOptimizeDiffItem(
                    id="opt-summary-1",
                    section="summary",
                    title=f"Soroti skill relevan untuk {role_label} di ringkasan",
                    before_text=before_sum,
                    after_text=after_sum,
                    rationale=(
                        f"Menempatkan skill yang memang sudah ada di CV ({skills_phrase}) "
                        "agar langsung terlihat saat ditinjau."
                    ),
                    source_evidence=f"Skill terverifikasi di CV: {skills_phrase}",
                    requires_user_confirmation=False,
                )
            )

    # 2. Experience impact reminder if descriptions lack measurable outcomes
    for idx, exp in enumerate(content.experience[:2]):
        if exp.description.strip() and not any(ch.isdigit() for ch in exp.description):
            suggestions.append(
                CVOptimizeDiffItem(
                    id=f"opt-exp-{idx + 1}",
                    section="experience",
                    title=f"Tambahkan hasil terukur pada peran {exp.role_title or 'pengalaman'}",
                    before_text=exp.description.strip(),
                    after_text=(
                        exp.description.strip()
                        + " [Konfirmasi metrik/dampak nyata Anda, misal: waktu proses atau jumlah pengguna]"
                    ),
                    rationale=(
                        "Setiap angka, metrik, atau tanggung jawab baru wajib dikonfirmasi langsung "
                        "oleh Anda sesuai fakta kerja."
                    ),
                    source_evidence=f"Entri pengalaman: {exp.role_title} ({exp.company})",
                    requires_user_confirmation=True,
                )
            )

    # 3. Missing required skills -> strict confirmation required, never auto-added
    if missing_req_skills:
        before_skills = ", ".join(content.skills) if content.skills else "(Kosong)"
        suggestions.append(
            CVOptimizeDiffItem(
                id="opt-skills-1",
                section="skills",
                title="Konfirmasi skill dari deskripsi pekerjaan yang belum tercantum",
                before_text=before_skills,
                after_text=", ".join(content.skills + missing_req_skills[:3]),
                rationale=(
                    "Skill berikut diminta oleh lowongan tetapi belum muncul di CV Anda. "
                    "Setujui hanya untuk skill yang benar-benar Anda kuasai."
                ),
                source_evidence=f"Persyaratan JD: {', '.join(missing_req_skills[:3])}",
                requires_user_confirmation=True,
            )
        )

    return CVOptimizeResponse(
        document_id=doc.id,
        target_job_title=job_title or parsed_jd.title,
        suggestions=suggestions,
    )


def enqueue_cv_export(
    db: Session,
    settings: Settings,
    actor: Actor,
    doc_id: str,
) -> CVExportAcceptedResponse:
    doc = get_owned_cv_or_raise(db, doc_id, actor)
    content = CVStructuredContent(**doc.content)
    max_pages = int((doc.template.layout_config if doc.template else {}).get("max_recommended_pages") or 2)
    warnings = detect_layout_warnings(content, max_recommended_pages=max_pages)

    task = AsyncTask(
        task_type="cv_export",
        owner_user_id=actor.user.id if actor.user else None,
        owner_guest_session_id=actor.guest.id if actor.guest else None,
        status="queued",
        progress=10,
        result_ref={"document_id": doc.id},
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    return CVExportAcceptedResponse(
        document_id=doc.id,
        task_id=task.id,
        status="queued",
        status_url=f"{settings.api_v1_prefix}/tasks/{task.id}",
        overflow_warnings=warnings,
    )


def run_cv_export_task(
    bind_engine,
    settings: Settings,
    doc_id: str,
    task_id: str,
) -> None:
    SessionFactory = sessionmaker(bind=bind_engine, autoflush=False, autocommit=False)
    with SessionFactory() as db:
        doc = db.get(CVDocument, doc_id)
        task = db.get(AsyncTask, task_id)
        if not doc or not task:
            return
        try:
            task.status = "running"
            task.progress = 40
            db.commit()

            content = CVStructuredContent(**doc.content)
            layout_cfg = doc.template.layout_config if doc.template else {}
            pdf_bytes, warnings = build_cv_pdf_bytes(content, layout_cfg)

            storage = get_storage(settings)
            key = f"cv-exports/{doc.id}/v{doc.version_no}.pdf"
            storage.put_bytes(key, pdf_bytes)

            task.status = "completed"
            task.progress = 100
            task.result_ref = {
                "document_id": doc.id,
                "file_key": key,
                "overflow_warnings": warnings,
            }
            db.commit()
        except Exception as exc:
            logger.exception(
                "CV export failed",
                extra={"extra_fields": {"document_id": doc_id, "error_type": type(exc).__name__}},
            )
            task.status = "failed"
            task.progress = 100
            task.error_payload = {
                "code": "CV_EXPORT_FAILED",
                "message": "Gagal mengekspor CV ke PDF.",
                "details": None,
            }
            db.commit()


def get_cv_export_download(
    db: Session,
    settings: Settings,
    actor: Actor,
    doc_id: str,
) -> CVExportDownloadResponse:
    doc = get_owned_cv_or_raise(db, doc_id, actor)
    storage = get_storage(settings)
    key = f"cv-exports/{doc.id}/v{doc.version_no}.pdf"
    if not storage.exists(key):
        # Fallback: check latest version key if exported right before minor status change
        raise AppError(
            code="CV_EXPORT_NOT_READY",
            message="Berkas PDF belum dibuat untuk versi ini. Jalankan export terlebih dahulu.",
            status_code=status.HTTP_409_CONFLICT,
        )

    content = CVStructuredContent(**doc.content)
    max_pages = int((doc.template.layout_config if doc.template else {}).get("max_recommended_pages") or 2)
    warnings = detect_layout_warnings(content, max_recommended_pages=max_pages)

    expires_epoch = int(time.time()) + settings.report_download_ttl_seconds
    sig = _sign_cv_export(doc.id, expires_epoch, settings.secret_key)
    url = (
        f"{settings.api_v1_prefix}/cv-documents/{doc.id}/export/file"
        f"?expires={expires_epoch}&signature={sig}&v={doc.version_no}"
    )
    return CVExportDownloadResponse(
        document_id=doc.id,
        download_url=url,
        expires_at=datetime.fromtimestamp(expires_epoch, tz=timezone.utc),
        overflow_warnings=warnings,
    )


def get_verified_cv_export_bytes(
    db: Session,
    settings: Settings,
    doc_id: str,
    expires: int,
    signature: str,
    version_no: int | None = None,
) -> bytes:
    if not _verify_cv_export(doc_id, expires, signature, settings.secret_key):
        raise AppError(
            code="INVALID_OR_EXPIRED_DOWNLOAD_URL",
            message="Tautan unduhan CV tidak valid atau sudah kedaluwarsa.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    doc = db.get(CVDocument, doc_id)
    if not doc:
        raise AppError(
            code="CV_DOCUMENT_NOT_FOUND",
            message="Dokumen CV tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    v = version_no or doc.version_no
    key = f"cv-exports/{doc.id}/v{v}.pdf"
    storage = get_storage(settings)
    if not storage.exists(key):
        raise AppError(
            code="CV_EXPORT_NOT_FOUND",
            message="Berkas PDF CV tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return storage.get_bytes(key)
