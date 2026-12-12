from __future__ import annotations

from datetime import timedelta

from fastapi import status
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import hash_token
from app.db.base import utc_now
from app.integrations.storage import get_storage
from app.modules.accounts.schemas import (
    AccountDeleteResponse,
    AuthResponse,
    CareerProfileOut,
    CareerProfileUpdateRequest,
    GuestTransferRequest,
    GuestTransferResponse,
    LoginRequest,
    MeResponse,
    RegisterRequest,
    UserOut,
    WorkspaceAnalysisItem,
    WorkspaceOverviewResponse,
    WorkspaceResumeItem,
)
from app.modules.accounts.security import (
    create_user_access_token,
    hash_password,
    verify_password,
)
from app.modules.applications.models import Application, CareerProfile, SavedJob, User
from app.modules.cv.models import CVDocument
from app.modules.matching.models import Analysis
from app.modules.reports.models import Report
from app.modules.resume.models import GuestSession, Resume
from app.modules.tasks.models import AsyncTask


def _user_out(user: User) -> UserOut:
    return UserOut(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        locale=user.locale,
        created_at=user.created_at,
    )


def _profile_out(profile: CareerProfile | None) -> CareerProfileOut:
    if not profile:
        return CareerProfileOut(career_stage="job_seeker")
    return CareerProfileOut(
        career_stage=profile.career_stage,
        headline=profile.headline,
        summary=profile.summary,
        target_roles=list(profile.target_roles or []),
        preferred_locations=list(profile.preferred_locations or []),
        work_modes=list(profile.work_modes or []),
        employment_types=list(profile.employment_types or []),
        salary_min=profile.salary_min,
        salary_max=profile.salary_max,
    )


def register_user(db: Session, settings: Settings, payload: RegisterRequest) -> AuthResponse:
    email_norm = payload.email.strip().lower()
    if "@" not in email_norm or "." not in email_norm.split("@")[-1]:
        raise AppError(
            code="INVALID_EMAIL",
            message="Format email tidak valid.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    existing = db.query(User).filter(User.email == email_norm).one_or_none()
    if existing and existing.deleted_at is None:
        raise AppError(
            code="EMAIL_ALREADY_REGISTERED",
            message="Email sudah terdaftar. Silakan masuk.",
            status_code=status.HTTP_409_CONFLICT,
        )

    user = User(
        email=email_norm,
        display_name=payload.display_name.strip(),
        password_hash=hash_password(payload.password),
        auth_provider="local",
        locale="id-ID",
    )
    db.add(user)
    db.flush()

    profile = CareerProfile(user_id=user.id, career_stage=payload.career_stage)
    db.add(profile)
    db.commit()
    db.refresh(user)
    db.refresh(profile)

    token = create_user_access_token(user.id, settings)
    return AuthResponse(
        access_token=token,
        user=_user_out(user),
        career_profile=_profile_out(profile),
    )


def login_user(db: Session, settings: Settings, payload: LoginRequest) -> AuthResponse:
    email_norm = payload.email.strip().lower()
    user = (
        db.query(User)
        .filter(User.email == email_norm, User.deleted_at.is_(None))
        .one_or_none()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise AppError(
            code="INVALID_CREDENTIALS",
            message="Email atau kata sandi salah.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    profile = db.query(CareerProfile).filter(CareerProfile.user_id == user.id).one_or_none()
    token = create_user_access_token(user.id, settings)
    return AuthResponse(
        access_token=token,
        user=_user_out(user),
        career_profile=_profile_out(profile),
    )


def get_me(db: Session, user: User) -> MeResponse:
    profile = db.query(CareerProfile).filter(CareerProfile.user_id == user.id).one_or_none()
    return MeResponse(user=_user_out(user), career_profile=_profile_out(profile))


def update_profile(
    db: Session,
    user: User,
    payload: CareerProfileUpdateRequest,
) -> MeResponse:
    if payload.display_name is not None:
        user.display_name = payload.display_name.strip()

    profile = db.query(CareerProfile).filter(CareerProfile.user_id == user.id).one_or_none()
    if not profile:
        profile = CareerProfile(user_id=user.id)
        db.add(profile)

    for field in (
        "career_stage",
        "headline",
        "summary",
        "target_roles",
        "preferred_locations",
        "work_modes",
        "employment_types",
        "salary_min",
        "salary_max",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(profile, field, val)

    db.commit()
    db.refresh(user)
    db.refresh(profile)
    return MeResponse(user=_user_out(user), career_profile=_profile_out(profile))


def transfer_guest_data_to_user(
    db: Session,
    settings: Settings,
    user: User,
    payload: GuestTransferRequest,
    header_guest_token: str | None = None,
) -> GuestTransferResponse:
    if not payload.consent_confirmed:
        raise AppError(
            code="CONSENT_REQUIRED",
            message="Persetujuan eksplisit wajib diberikan sebelum memindahkan data tamu ke akun.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    raw_guest_token = (payload.guest_session_token or header_guest_token or "").strip()
    if not raw_guest_token:
        raise AppError(
            code="GUEST_TOKEN_REQUIRED",
            message="Token sesi tamu diperlukan untuk memindahkan data.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    guest = (
        db.query(GuestSession)
        .filter(GuestSession.token_hash == hash_token(raw_guest_token, settings.secret_key))
        .one_or_none()
    )
    if not guest:
        raise AppError(
            code="INVALID_GUEST_SESSION",
            message="Token sesi tamu tidak valid.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    if guest.expires_at <= utc_now():
        raise AppError(
            code="GUEST_SESSION_EXPIRED",
            message="Sesi tamu sudah kedaluwarsa.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    transferred_resumes: list[str] = []
    for rid in dict.fromkeys(payload.resume_ids):
        resume = db.get(Resume, rid)
        if not resume or resume.deleted_at is not None:
            continue
        if resume.guest_session_id != guest.id:
            raise AppError(
                code="FORBIDDEN",
                message="Anda tidak dapat memindahkan resume milik sesi lain.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        resume.owner_user_id = user.id
        resume.guest_session_id = None
        transferred_resumes.append(resume.id)

    transferred_analyses: list[str] = []
    for aid in dict.fromkeys(payload.analysis_ids):
        analysis = db.get(Analysis, aid)
        if not analysis:
            continue
        if analysis.guest_session_id != guest.id:
            raise AppError(
                code="FORBIDDEN",
                message="Anda tidak dapat memindahkan analisis milik sesi lain.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        analysis.owner_user_id = user.id
        analysis.guest_session_id = None
        analysis.expires_at = None
        # Extend report retention when analysis moves to persistent account
        for rep in db.query(Report).filter(Report.analysis_id == analysis.id).all():
            rep.expires_at = utc_now() + timedelta(days=365)
        transferred_analyses.append(analysis.id)

    db.commit()
    return GuestTransferResponse(
        transferred_resume_ids=transferred_resumes,
        transferred_analysis_ids=transferred_analyses,
    )


def get_workspace_overview(db: Session, user: User) -> WorkspaceOverviewResponse:
    profile = db.query(CareerProfile).filter(CareerProfile.user_id == user.id).one_or_none()
    resumes = (
        db.query(Resume)
        .filter(Resume.owner_user_id == user.id, Resume.deleted_at.is_(None))
        .order_by(Resume.created_at.desc())
        .all()
    )
    analyses = (
        db.query(Analysis)
        .filter(Analysis.owner_user_id == user.id)
        .order_by(Analysis.created_at.desc())
        .limit(50)
        .all()
    )
    saved_jobs_count = db.query(SavedJob).filter(SavedJob.user_id == user.id).count()
    applications_count = db.query(Application).filter(Application.user_id == user.id).count()

    return WorkspaceOverviewResponse(
        user=_user_out(user),
        career_profile=_profile_out(profile),
        resumes=[
            WorkspaceResumeItem(
                resume_id=r.id,
                title=r.title,
                parse_status=r.parse_status,
                active_version_id=r.active_version_id,
                created_at=r.created_at,
            )
            for r in resumes
        ],
        analyses=[
            WorkspaceAnalysisItem(
                analysis_id=a.id,
                resume_version_id=a.resume_version_id,
                status=a.status,
                score=a.score_numeric,
                insufficient_information=a.insufficient_information,
                job_snapshot=a.job_snapshot,
                created_at=a.created_at,
            )
            for a in analyses
        ],
        saved_jobs_count=saved_jobs_count,
        applications_count=applications_count,
    )


def delete_account_and_data(
    db: Session, settings: Settings, user: User
) -> AccountDeleteResponse:
    storage = get_storage(settings)
    deleted_files = 0

    user_resumes = db.query(Resume).filter(Resume.owner_user_id == user.id).all()
    for r in user_resumes:
        if r.source_file_key and storage.delete(r.source_file_key):
            deleted_files += 1
        db.delete(r)

    user_analyses = db.query(Analysis).filter(Analysis.owner_user_id == user.id).all()
    for a in user_analyses:
        for rep in db.query(Report).filter(Report.analysis_id == a.id).all():
            if rep.file_key and storage.delete(rep.file_key):
                deleted_files += 1
            db.delete(rep)
        db.delete(a)

    db.query(CVDocument).filter(CVDocument.owner_user_id == user.id).delete(synchronize_session=False)
    db.query(SavedJob).filter(SavedJob.user_id == user.id).delete(synchronize_session=False)
    db.query(Application).filter(Application.user_id == user.id).delete(synchronize_session=False)
    db.query(AsyncTask).filter(AsyncTask.owner_user_id == user.id).delete(synchronize_session=False)
    db.query(CareerProfile).filter(CareerProfile.user_id == user.id).delete(
        synchronize_session=False
    )

    db.delete(user)
    db.commit()

    return AccountDeleteResponse(
        deleted=True,
        deleted_files=deleted_files,
        deleted_resumes=len(user_resumes),
        deleted_analyses=len(user_analyses),
    )
