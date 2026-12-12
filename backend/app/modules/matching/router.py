from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Header, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.modules.accounts.dependencies import Actor, get_current_actor
from app.modules.matching.schemas import (
    AnalysisAcceptedResponse,
    AnalysisCreateRequest,
    AnalysisResultResponse,
)
from app.modules.matching.service import (
    analysis_to_response,
    enqueue_analysis_for_actor,
    get_owned_analysis_for_actor_or_raise,
    run_analysis_task,
)

router = APIRouter(prefix="/analyses", tags=["analyses"])


@router.post(
    "",
    response_model=AnalysisAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def post_create_analysis(
    payload: AnalysisCreateRequest,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnalysisAcceptedResponse:
    accepted, already_exists = enqueue_analysis_for_actor(
        db=db,
        settings=settings,
        actor=actor,
        payload=payload,
        idempotency_key=idempotency_key,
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


@router.get("/{analysis_id}", response_model=AnalysisResultResponse)
def get_analysis(
    analysis_id: str,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> AnalysisResultResponse:
    analysis = get_owned_analysis_for_actor_or_raise(db, analysis_id, actor)
    return analysis_to_response(analysis)
