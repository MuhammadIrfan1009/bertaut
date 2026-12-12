from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.accounts.dependencies import get_current_user
from app.modules.applications.models import User
from app.modules.applications.schemas import (
    ApplicationCreateRequest,
    ApplicationListResponse,
    ApplicationOut,
    ApplicationUpdateRequest,
    SavedJobListResponse,
    SavedJobOut,
)
from app.modules.applications.service import (
    create_application,
    delete_application,
    list_applications,
    list_saved_jobs,
    save_job_for_user,
    unsave_job_for_user,
    update_application,
)

router = APIRouter(tags=["saved-jobs-and-applications"])


@router.post("/jobs/{job_id}/save", response_model=SavedJobOut, status_code=status.HTTP_201_CREATED)
def post_save_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SavedJobOut:
    return save_job_for_user(db, user, job_id)


@router.delete("/jobs/{job_id}/save", status_code=status.HTTP_204_NO_CONTENT)
def delete_save_job(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    unsave_job_for_user(db, user, job_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/saved-jobs", response_model=SavedJobListResponse)
def get_saved_jobs(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SavedJobListResponse:
    return list_saved_jobs(db, user)


@router.get("/applications", response_model=ApplicationListResponse)
def get_applications(
    status_filter: str | None = Query(default=None, alias="status"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationListResponse:
    return list_applications(db, user, status_filter=status_filter)


@router.post("/applications", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED)
def post_application(
    payload: ApplicationCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationOut:
    return create_application(db, user, payload)


@router.patch("/applications/{application_id}", response_model=ApplicationOut)
def patch_application(
    application_id: str,
    payload: ApplicationUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationOut:
    return update_application(db, user, application_id, payload)


@router.delete("/applications/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application_endpoint(
    application_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    delete_application(db, user, application_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
