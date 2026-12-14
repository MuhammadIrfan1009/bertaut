from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from fastapi import status
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.core.logging import get_logger
from app.core.security import sign_download_token, verify_download_token
from app.db.base import is_valid_uuid, utc_now
from app.integrations.storage import get_storage
from app.modules.accounts.dependencies import Actor
from app.modules.matching.models import Analysis
from app.modules.matching.service import (
    _actor_owns_analysis,
    get_owned_analysis_for_actor_or_raise,
)
from app.modules.reports.models import Report
from app.modules.reports.pdf_builder import build_analysis_report_pdf
from app.modules.reports.schemas import ReportAcceptedResponse, ReportDownloadResponse
from app.modules.resume.models import GuestSession
from app.modules.tasks.models import AsyncTask

logger = get_logger(__name__)


def enqueue_report_generation_for_actor(
    db: Session,
    settings: Settings,
    actor: Actor,
    analysis_id: str,
) -> tuple[ReportAcceptedResponse, str]:
    analysis = get_owned_analysis_for_actor_or_raise(db, analysis_id, actor)
    if analysis.status != "completed":
        raise AppError(
            code="ANALYSIS_NOT_READY",
            message="Analisis belum selesai dijalankan.",
            status_code=status.HTTP_409_CONFLICT,
        )

    expires_at = analysis.expires_at or (
        utc_now() + timedelta(hours=settings.guest_session_ttl_hours)
    )
    report = Report(
        analysis_id=analysis.id,
        file_key="",
        format="pdf",
        expires_at=expires_at,
    )
    db.add(report)
    db.flush()
    prefix = f"users/{actor.user.id}" if actor.user else f"guest/{actor.guest.id}"  # type: ignore[union-attr]
    report.file_key = f"{prefix}/reports/{report.id}.pdf"

    task = AsyncTask(
        task_type="report_generation",
        owner_user_id=actor.user.id if actor.user else None,
        owner_guest_session_id=actor.guest.id if actor.guest else None,
        status="queued",
        progress=10,
        result_ref={"report_id": report.id, "analysis_id": analysis.id},
    )
    db.add(task)
    db.commit()
    db.refresh(report)
    db.refresh(task)

    return (
        ReportAcceptedResponse(
            report_id=report.id,
            task_id=task.id,
            status="queued",
            status_url=f"{settings.api_v1_prefix}/tasks/{task.id}",
        ),
        analysis.id,
    )


def enqueue_report_generation(
    db: Session,
    settings: Settings,
    guest: GuestSession,
    analysis_id: str,
) -> tuple[ReportAcceptedResponse, str]:
    return enqueue_report_generation_for_actor(db, settings, Actor(guest=guest), analysis_id)


def run_report_generation_task(
    bind_engine,
    settings: Settings,
    report_id: str,
    analysis_id: str,
    task_id: str,
) -> None:
    SessionFactory = sessionmaker(bind=bind_engine, autoflush=False, autocommit=False)
    with SessionFactory() as db:
        report = db.get(Report, report_id) if is_valid_uuid(report_id) else None
        analysis = db.get(Analysis, analysis_id)
        task = db.get(AsyncTask, task_id)
        if not report or not analysis or not task:
            return
        try:
            task.status = "running"
            task.progress = 40
            db.commit()

            pdf_bytes = build_analysis_report_pdf(analysis)
            storage = get_storage(settings)
            storage.put_bytes(report.file_key, pdf_bytes)

            task.status = "completed"
            task.progress = 100
            task.result_ref = {"report_id": report.id, "analysis_id": analysis.id}
            db.commit()
        except Exception as exc:
            logger.exception(
                "Report PDF generation failed",
                extra={"extra_fields": {"report_id": report_id, "error_type": type(exc).__name__}},
            )
            task.status = "failed"
            task.progress = 100
            task.error_payload = {
                "code": "REPORT_GENERATION_FAILED",
                "message": "Gagal membuat berkas laporan PDF.",
                "details": None,
            }
            db.commit()


def get_signed_report_download_for_actor(
    db: Session,
    settings: Settings,
    actor: Actor,
    report_id: str,
) -> ReportDownloadResponse:
    report = db.get(Report, report_id) if is_valid_uuid(report_id) else None
    if not report:
        raise AppError(
            code="REPORT_NOT_FOUND",
            message="Laporan tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    analysis = db.get(Analysis, report.analysis_id)
    if not analysis or not _actor_owns_analysis(actor, analysis):
        raise AppError(
            code="FORBIDDEN",
            message="Anda tidak memiliki akses ke laporan ini.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if report.expires_at <= utc_now():
        raise AppError(
            code="REPORT_EXPIRED",
            message="Masa berlaku laporan telah berakhir.",
            status_code=status.HTTP_410_GONE,
        )

    storage = get_storage(settings)
    if not storage.exists(report.file_key):
        raise AppError(
            code="REPORT_NOT_READY",
            message="Berkas laporan sedang dibuat atau tidak tersedia.",
            status_code=status.HTTP_409_CONFLICT,
        )

    expires_epoch = int(time.time()) + settings.report_download_ttl_seconds
    signature = sign_download_token(report.id, expires_epoch, settings.secret_key)
    url = (
        f"{settings.api_v1_prefix}/reports/{report.id}/file"
        f"?expires={expires_epoch}&signature={signature}"
    )
    return ReportDownloadResponse(
        report_id=report.id,
        download_url=url,
        expires_at=datetime.fromtimestamp(expires_epoch, tz=timezone.utc),
    )


def get_signed_report_download(
    db: Session,
    settings: Settings,
    guest: GuestSession,
    report_id: str,
) -> ReportDownloadResponse:
    return get_signed_report_download_for_actor(db, settings, Actor(guest=guest), report_id)


def get_verified_report_bytes(
    db: Session,
    settings: Settings,
    report_id: str,
    expires: int,
    signature: str,
) -> bytes:
    if not verify_download_token(report_id, expires, signature, settings.secret_key):
        raise AppError(
            code="INVALID_OR_EXPIRED_DOWNLOAD_URL",
            message="Tautan unduhan tidak valid atau sudah kedaluwarsa.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    report = db.get(Report, report_id) if is_valid_uuid(report_id) else None
    if not report:
        raise AppError(
            code="REPORT_NOT_FOUND",
            message="Laporan tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if report.expires_at <= utc_now():
        raise AppError(
            code="REPORT_EXPIRED",
            message="Masa berlaku laporan telah berakhir.",
            status_code=status.HTTP_410_GONE,
        )

    storage = get_storage(settings)
    if not storage.exists(report.file_key):
        raise AppError(
            code="REPORT_NOT_FOUND",
            message="Berkas laporan tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return storage.get_bytes(report.file_key)
