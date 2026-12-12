from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.modules.accounts.dependencies import Actor, get_current_actor
from app.modules.reports.schemas import ReportAcceptedResponse, ReportDownloadResponse
from app.modules.reports.service import (
    enqueue_report_generation_for_actor,
    get_signed_report_download_for_actor,
    get_verified_report_bytes,
    run_report_generation_task,
)

router = APIRouter(tags=["reports"])


@router.post(
    "/analyses/{analysis_id}/report",
    response_model=ReportAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def post_generate_report(
    analysis_id: str,
    background_tasks: BackgroundTasks,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReportAcceptedResponse:
    accepted, target_analysis_id = enqueue_report_generation_for_actor(
        db=db,
        settings=settings,
        actor=actor,
        analysis_id=analysis_id,
    )
    background_tasks.add_task(
        run_report_generation_task,
        db.get_bind(),
        settings,
        accepted.report_id,
        target_analysis_id,
        accepted.task_id,
    )
    return accepted


@router.get("/reports/{report_id}/download", response_model=ReportDownloadResponse)
def get_report_download_url(
    report_id: str,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReportDownloadResponse:
    return get_signed_report_download_for_actor(
        db=db, settings=settings, actor=actor, report_id=report_id
    )


@router.get("/reports/{report_id}/file")
def get_report_file(
    report_id: str,
    expires: int = Query(...),
    signature: str = Query(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    pdf_bytes = get_verified_report_bytes(
        db=db,
        settings=settings,
        report_id=report_id,
        expires=expires,
        signature=signature,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="bertaut-report-{report_id}.pdf"',
            "Cache-Control": "no-store",
        },
    )
