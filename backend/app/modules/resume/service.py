from __future__ import annotations

from datetime import timedelta

from fastapi import status
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.core.logging import get_logger
from app.core.security import generate_guest_token, hash_token
from app.db.base import is_valid_uuid, utc_now
from app.integrations.storage import get_storage
from app.modules.accounts.dependencies import Actor
from app.modules.matching.models import Skill
from app.modules.resume.models import (
    Education,
    Experience,
    GuestSession,
    Resume,
    ResumeSkill,
    ResumeVersion,
)
from app.modules.resume.parser import parse_resume_pdf
from app.modules.resume.pdf_validator import validate_pdf_bytes
from app.modules.resume.schemas import (
    GuestSessionResponse,
    ManualResumeCreateRequest,
    ResumeMetadataResponse,
    ResumeVersionResponse,
    ResumeVersionUpdateRequest,
    StructuredResumeContent,
)
from app.modules.tasks.models import AsyncTask

logger = get_logger(__name__)


def create_guest_session(
    db: Session,
    settings: Settings,
    consent_accepted: bool = True,
    privacy_notice_version: str = "v1",
) -> GuestSessionResponse:
    raw_token = generate_guest_token()
    expires_at = utc_now() + timedelta(hours=settings.guest_session_ttl_hours)
    consent_state = {
        "accepted": consent_accepted,
        "privacy_notice_version": privacy_notice_version,
        "accepted_at": utc_now().isoformat(),
    }
    guest = GuestSession(
        token_hash=hash_token(raw_token, settings.secret_key),
        expires_at=expires_at,
        consent_state=consent_state,
    )
    db.add(guest)
    db.commit()
    db.refresh(guest)
    return GuestSessionResponse(
        session_id=guest.id,
        session_token=raw_token,
        expires_at=guest.expires_at,
        consent_state=guest.consent_state,
    )


def _persist_version_children(
    db: Session,
    version: ResumeVersion,
    content: StructuredResumeContent,
    source: str,
) -> None:
    skill_lookup: dict[str, Skill] = {}
    for skill_row in db.query(Skill).filter(Skill.is_active.is_(True)).all():
        skill_lookup[skill_row.canonical_name.lower()] = skill_row
        for alias in skill_row.aliases or []:
            skill_lookup[alias.lower()] = skill_row

    for exp in content.experiences:
        db.add(
            Experience(
                resume_version_id=version.id,
                role_title=exp.role_title,
                company=exp.company,
                location=exp.location,
                start_date=exp.start_date,
                end_date=exp.end_date,
                is_current=exp.is_current,
                description=exp.description,
                achievements=exp.achievements,
                evidence=exp.evidence.model_dump() if exp.evidence else {},
            )
        )

    for edu in content.educations:
        db.add(
            Education(
                resume_version_id=version.id,
                institution=edu.institution,
                degree=edu.degree,
                field=edu.field,
                start_date=edu.start_date,
                end_date=edu.end_date,
                description=edu.description,
            )
        )

    for sk in content.skills:
        matched_skill = skill_lookup.get(
            (sk.canonical_name or sk.name).strip().lower()
        )
        db.add(
            ResumeSkill(
                resume_version_id=version.id,
                skill_id=matched_skill.id if matched_skill else None,
                raw_name=sk.name,
                proficiency=sk.proficiency,
                evidence_text=sk.evidence_text,
                evidence_section=sk.evidence_section,
                confidence=sk.confidence,
                source=source,
            )
        )


def _version_to_response(version: ResumeVersion) -> ResumeVersionResponse:
    return ResumeVersionResponse(
        version_id=version.id,
        resume_id=version.resume_id,
        version_no=version.version_no,
        source_type=version.source_type,  # type: ignore[arg-type]
        parser_version=version.parser_version,
        plain_text=version.plain_text or "",
        structured_content=StructuredResumeContent(**version.structured_content),
        created_at=version.created_at,
    )


def _resume_to_response(db: Session, resume: Resume) -> ResumeMetadataResponse:
    active_version_resp = None
    if resume.active_version_id:
        active_ver = db.get(ResumeVersion, resume.active_version_id)
        if active_ver:
            active_version_resp = _version_to_response(active_ver)

    return ResumeMetadataResponse(
        resume_id=resume.id,
        title=resume.title,
        mime_type=resume.mime_type,
        file_size=resume.file_size,
        page_count=resume.page_count,
        parse_status=resume.parse_status,
        active_version_id=resume.active_version_id,
        active_version=active_version_resp,
        created_at=resume.created_at,
    )


def _actor_owns_resume(actor: Actor, resume: Resume) -> bool:
    if actor.user is not None:
        return resume.owner_user_id == actor.user.id
    if actor.guest is not None:
        return resume.guest_session_id == actor.guest.id
    return False


def get_owned_resume_for_actor_or_raise(db: Session, resume_id: str, actor: Actor) -> Resume:
    resume = db.get(Resume, resume_id) if is_valid_uuid(resume_id) else None
    if not resume or resume.deleted_at is not None:
        raise AppError(
            code="RESUME_NOT_FOUND",
            message="Resume tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if not _actor_owns_resume(actor, resume):
        raise AppError(
            code="FORBIDDEN",
            message="Anda tidak memiliki akses ke resume ini.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return resume


def get_owned_resume_or_raise(db: Session, resume_id: str, guest: GuestSession) -> Resume:
    return get_owned_resume_for_actor_or_raise(db, resume_id, Actor(guest=guest))


def upload_resume_for_actor(
    db: Session,
    settings: Settings,
    actor: Actor,
    filename: str | None,
    content_type: str | None,
    data: bytes,
    title: str | None = None,
) -> ResumeMetadataResponse:
    validated = validate_pdf_bytes(data, content_type, settings)
    resume_title = (title or filename or "Untitled Resume").strip()[:255] or "Untitled Resume"

    resume = Resume(
        owner_user_id=actor.user.id if actor.user else None,
        guest_session_id=actor.guest.id if actor.guest else None,
        title=resume_title,
        mime_type="application/pdf",
        file_size=validated.file_size,
        page_count=validated.page_count,
        parse_status="uploaded",
    )
    db.add(resume)
    db.flush()

    storage = get_storage(settings)
    prefix = f"users/{actor.user.id}" if actor.user else f"guest/{actor.guest.id}"  # type: ignore[union-attr]
    storage_key = f"{prefix}/resumes/{resume.id}/source.pdf"
    storage.put_bytes(storage_key, data)
    resume.source_file_key = storage_key

    db.commit()
    db.refresh(resume)
    return _resume_to_response(db, resume)


def upload_guest_resume(
    db: Session,
    settings: Settings,
    guest: GuestSession,
    filename: str | None,
    content_type: str | None,
    data: bytes,
    title: str | None = None,
) -> ResumeMetadataResponse:
    return upload_resume_for_actor(
        db=db,
        settings=settings,
        actor=Actor(guest=guest),
        filename=filename,
        content_type=content_type,
        data=data,
        title=title,
    )


def create_manual_resume_for_actor(
    db: Session,
    settings: Settings,
    actor: Actor,
    payload: ManualResumeCreateRequest,
) -> ResumeMetadataResponse:
    resume = Resume(
        owner_user_id=actor.user.id if actor.user else None,
        guest_session_id=actor.guest.id if actor.guest else None,
        title=payload.title.strip(),
        parse_status="manual",
    )
    db.add(resume)
    db.flush()

    plain_text = _build_plain_text(payload.structured_content)
    version = ResumeVersion(
        resume_id=resume.id,
        version_no=1,
        source_type="manual",
        structured_content=payload.structured_content.model_dump(),
        plain_text=plain_text,
        parser_version=settings.parser_version,
        created_by_user_id=actor.user.id if actor.user else None,
    )
    db.add(version)
    db.flush()
    _persist_version_children(db, version, payload.structured_content, source="manual")

    resume.active_version_id = version.id
    db.commit()
    db.refresh(resume)
    return _resume_to_response(db, resume)


def create_manual_resume(
    db: Session,
    settings: Settings,
    guest: GuestSession,
    payload: ManualResumeCreateRequest,
) -> ResumeMetadataResponse:
    return create_manual_resume_for_actor(
        db=db, settings=settings, actor=Actor(guest=guest), payload=payload
    )


def _build_plain_text(content: StructuredResumeContent) -> str:
    parts: list[str] = []
    if content.headline:
        parts.append(content.headline)
    if content.summary:
        parts.append(content.summary)
    for exp in content.experiences:
        parts.append(f"{exp.role_title} {exp.company} {exp.description}")
    for edu in content.educations:
        parts.append(f"{edu.institution} {edu.degree or ''} {edu.field or ''}")
    if content.skills:
        parts.append("Skills: " + ", ".join(s.name for s in content.skills))
    return "\n".join(p.strip() for p in parts if p and p.strip())


def enqueue_resume_parse_for_actor(
    db: Session,
    resume: Resume,
    actor: Actor,
) -> AsyncTask:
    if not resume.source_file_key:
        raise AppError(
            code="NO_SOURCE_FILE",
            message="Resume ini tidak memiliki berkas PDF untuk diparsing.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    resume.parse_status = "queued"
    task = AsyncTask(
        task_type="resume_parse",
        owner_user_id=actor.user.id if actor.user else None,
        owner_guest_session_id=actor.guest.id if actor.guest else None,
        status="queued",
        progress=10,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def enqueue_resume_parse(
    db: Session,
    resume: Resume,
    guest: GuestSession,
) -> AsyncTask:
    return enqueue_resume_parse_for_actor(db, resume, Actor(guest=guest))


def run_resume_parse_task(
    bind_engine,
    settings: Settings,
    task_id: str,
    resume_id: str,
) -> None:
    SessionFactory = sessionmaker(bind=bind_engine, autoflush=False, autocommit=False)
    with SessionFactory() as db:
        task = db.get(AsyncTask, task_id)
        resume = db.get(Resume, resume_id)
        if not task or not resume or not resume.source_file_key:
            return
        try:
            task.status = "running"
            task.progress = 30
            resume.parse_status = "parsing"
            db.commit()

            storage = get_storage(settings)
            pdf_bytes = storage.get_bytes(resume.source_file_key)
            parsed = parse_resume_pdf(pdf_bytes, db, settings)
            if parsed is None:
                resume.parse_status = "failed"
                task.status = "failed"
                task.progress = 100
                task.error_payload = {
                    "code": "SCANNED_PDF_UNSUPPORTED",
                    "message": (
                        "PDF terdeteksi seperti gambar scan dengan teks sangat minim. "
                        "Silakan gunakan jalur isi manual."
                    ),
                    "details": {"resume_id": resume.id},
                }
                db.commit()
                return

            latest = (
                db.query(ResumeVersion)
                .filter(ResumeVersion.resume_id == resume.id)
                .order_by(ResumeVersion.version_no.desc())
                .first()
            )
            next_version_no = (latest.version_no + 1) if latest else 1

            version = ResumeVersion(
                resume_id=resume.id,
                version_no=next_version_no,
                source_type="upload",
                structured_content=parsed.structured_content.model_dump(),
                plain_text=parsed.plain_text,
                parser_version=settings.parser_version,
            )
            db.add(version)
            db.flush()
            _persist_version_children(db, version, parsed.structured_content, source="parser")

            resume.active_version_id = version.id
            resume.parse_status = "parsed"
            task.status = "completed"
            task.progress = 100
            task.result_ref = {
                "resume_id": resume.id,
                "version_id": version.id,
                "version_no": version.version_no,
            }
            db.commit()
        except Exception as exc:
            logger.exception(
                "Resume parse task failed",
                extra={"extra_fields": {"task_id": task_id, "error_type": type(exc).__name__}},
            )
            resume.parse_status = "failed"
            task.status = "failed"
            task.progress = 100
            task.error_payload = {
                "code": "PARSE_FAILED",
                "message": "Gagal memproses struktur CV. Silakan gunakan jalur isi manual.",
                "details": None,
            }
            db.commit()


def create_corrected_resume_version_for_actor(
    db: Session,
    settings: Settings,
    actor: Actor,
    version_id: str,
    payload: ResumeVersionUpdateRequest,
) -> ResumeVersionResponse:
    base_version = db.get(ResumeVersion, version_id) if is_valid_uuid(version_id) else None
    if not base_version:
        raise AppError(
            code="RESUME_VERSION_NOT_FOUND",
            message="Versi resume tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    resume = get_owned_resume_for_actor_or_raise(db, base_version.resume_id, actor)
    latest = (
        db.query(ResumeVersion)
        .filter(ResumeVersion.resume_id == resume.id)
        .order_by(ResumeVersion.version_no.desc())
        .first()
    )
    next_version_no = (latest.version_no + 1) if latest else 1

    new_version = ResumeVersion(
        resume_id=resume.id,
        version_no=next_version_no,
        source_type="editor",
        structured_content=payload.structured_content.model_dump(),
        plain_text=_build_plain_text(payload.structured_content),
        parser_version=settings.parser_version,
        created_by_user_id=actor.user.id if actor.user else None,
    )
    db.add(new_version)
    db.flush()
    _persist_version_children(db, new_version, payload.structured_content, source="manual")

    if payload.title and payload.title.strip():
        resume.title = payload.title.strip()[:255]
    resume.active_version_id = new_version.id
    if resume.parse_status == "failed":
        resume.parse_status = "manual"

    db.commit()
    db.refresh(new_version)
    return _version_to_response(new_version)


def create_corrected_resume_version(
    db: Session,
    settings: Settings,
    guest: GuestSession,
    version_id: str,
    payload: ResumeVersionUpdateRequest,
) -> ResumeVersionResponse:
    return create_corrected_resume_version_for_actor(
        db=db,
        settings=settings,
        actor=Actor(guest=guest),
        version_id=version_id,
        payload=payload,
    )
