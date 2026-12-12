from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.logging import get_logger
from app.db.base import utc_now
from app.integrations.storage import get_storage
from app.modules.matching.models import Analysis
from app.modules.reports.models import Report
from app.modules.resume.models import GuestSession, Resume
from app.modules.tasks.models import AsyncTask

logger = get_logger(__name__)


@dataclass
class RetentionCleanupResult:
    deleted_reports: int
    deleted_analyses: int
    deleted_guest_sessions: int
    deleted_files: int


def purge_expired_guest_data(db: Session, settings: Settings) -> RetentionCleanupResult:
    now = utc_now()
    storage = get_storage(settings)
    deleted_files = 0

    # 1. Expired reports
    expired_reports = db.query(Report).filter(Report.expires_at <= now).all()
    for rep in expired_reports:
        if rep.file_key and storage.delete(rep.file_key):
            deleted_files += 1
        db.delete(rep)

    # 2. Expired analyses (whose reports might also have file keys)
    expired_analyses = db.query(Analysis).filter(Analysis.expires_at <= now).all()
    for an in expired_analyses:
        for rep in db.query(Report).filter(Report.analysis_id == an.id).all():
            if rep.file_key and storage.delete(rep.file_key):
                deleted_files += 1
            db.delete(rep)
        db.delete(an)

    # 3. Expired guest sessions + their uploaded CV files + tasks
    expired_guests = db.query(GuestSession).filter(GuestSession.expires_at <= now).all()
    expired_guest_ids = [g.id for g in expired_guests]
    if expired_guest_ids:
        resumes = (
            db.query(Resume)
            .filter(Resume.guest_session_id.in_(expired_guest_ids))
            .all()
        )
        for res in resumes:
            if res.source_file_key and storage.delete(res.source_file_key):
                deleted_files += 1
        db.query(AsyncTask).filter(
            AsyncTask.owner_guest_session_id.in_(expired_guest_ids)
        ).delete(synchronize_session=False)
        for g in expired_guests:
            db.delete(g)

    db.commit()
    result = RetentionCleanupResult(
        deleted_reports=len(expired_reports),
        deleted_analyses=len(expired_analyses),
        deleted_guest_sessions=len(expired_guests),
        deleted_files=deleted_files,
    )
    logger.info(
        "Retention cleanup completed",
        extra={
            "extra_fields": {
                "deleted_reports": result.deleted_reports,
                "deleted_analyses": result.deleted_analyses,
                "deleted_guest_sessions": result.deleted_guest_sessions,
                "deleted_files": result.deleted_files,
            }
        },
    )
    return result
