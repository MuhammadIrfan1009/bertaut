from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import enforce_rate_limit
from app.db.session import get_db
from app.modules.accounts.dependencies import Actor, get_current_actor
from app.modules.resume.schemas import (
    GuestSessionCreateRequest,
    GuestSessionResponse,
    ManualResumeCreateRequest,
    ResumeMetadataResponse,
    ResumeVersionResponse,
    ResumeVersionUpdateRequest,
)
from app.modules.resume.service import (
    _resume_to_response,
    create_corrected_resume_version_for_actor,
    create_guest_session,
    create_manual_resume_for_actor,
    enqueue_resume_parse_for_actor,
    get_owned_resume_for_actor_or_raise,
    run_resume_parse_task,
    upload_resume_for_actor,
)
from app.modules.tasks.schemas import TaskAcceptedResponse

router = APIRouter(tags=["guest-and-resumes"])


@router.post(
    "/guest-sessions",
    response_model=GuestSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_guest_session(
    request: Request,
    payload: GuestSessionCreateRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GuestSessionResponse:
    client_ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(
        "guest_sessions", client_ip, settings.rate_limit_guest_sessions, settings
    )
    body = payload or GuestSessionCreateRequest()
    return create_guest_session(
        db=db,
        settings=settings,
        consent_accepted=body.consent_accepted,
        privacy_notice_version=body.privacy_notice_version,
    )


@router.post(
    "/resumes/upload",
    response_model=ResumeMetadataResponse,
    status_code=status.HTTP_201_CREATED,
)
async def post_upload_resume(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResumeMetadataResponse:
    owner_key = actor.user.id if actor.user else actor.guest.id  # type: ignore[union-attr]
    enforce_rate_limit("uploads", owner_key, settings.rate_limit_uploads, settings)
    data = await file.read()
    return upload_resume_for_actor(
        db=db,
        settings=settings,
        actor=actor,
        filename=file.filename,
        content_type=file.content_type,
        data=data,
        title=title,
    )


@router.post(
    "/resumes/manual",
    response_model=ResumeMetadataResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_manual_resume(
    payload: ManualResumeCreateRequest,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResumeMetadataResponse:
    return create_manual_resume_for_actor(db=db, settings=settings, actor=actor, payload=payload)


@router.get("/resumes/{resume_id}", response_model=ResumeMetadataResponse)
def get_resume(
    resume_id: str,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> ResumeMetadataResponse:
    resume = get_owned_resume_for_actor_or_raise(db, resume_id, actor)
    return _resume_to_response(db, resume)


@router.post(
    "/resumes/{resume_id}/parse",
    response_model=TaskAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def post_parse_resume(
    resume_id: str,
    background_tasks: BackgroundTasks,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TaskAcceptedResponse:
    resume = get_owned_resume_for_actor_or_raise(db, resume_id, actor)
    task = enqueue_resume_parse_for_actor(db, resume, actor)
    background_tasks.add_task(
        run_resume_parse_task,
        db.get_bind(),
        settings,
        task.id,
        resume.id,
    )
    return TaskAcceptedResponse(
        task_id=task.id,
        status=task.status,  # type: ignore[arg-type]
        status_url=f"{settings.api_v1_prefix}/tasks/{task.id}",
    )


@router.put("/resume-versions/{version_id}", response_model=ResumeVersionResponse)
def put_resume_version(
    version_id: str,
    payload: ResumeVersionUpdateRequest,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResumeVersionResponse:
    return create_corrected_resume_version_for_actor(
        db=db,
        settings=settings,
        actor=actor,
        version_id=version_id,
        payload=payload,
    )
