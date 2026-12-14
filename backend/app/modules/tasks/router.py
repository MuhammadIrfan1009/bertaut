from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.base import is_valid_uuid
from app.db.session import get_db
from app.modules.accounts.dependencies import Actor, get_current_actor
from app.modules.tasks.models import AsyncTask
from app.modules.tasks.schemas import TaskErrorPayload, TaskStatusResponse

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("/{task_id}", response_model=TaskStatusResponse)
def get_task_status(
    task_id: str,
    db: Session = Depends(get_db),
    actor: Actor = Depends(get_current_actor),
) -> TaskStatusResponse:
    task = db.get(AsyncTask, task_id) if is_valid_uuid(task_id) else None
    if not task:
        raise AppError(
            code="TASK_NOT_FOUND",
            message="Task tidak ditemukan.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if task.owner_user_id:
        if not actor.user or actor.user.id != task.owner_user_id:
            raise AppError(
                code="FORBIDDEN",
                message="Anda tidak memiliki akses ke task ini.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
    elif task.owner_guest_session_id:
        if not actor.guest or actor.guest.id != task.owner_guest_session_id:
            raise AppError(
                code="FORBIDDEN",
                message="Anda tidak memiliki akses ke task ini.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    err = TaskErrorPayload(**task.error_payload) if task.error_payload else None
    return TaskStatusResponse(
        task_id=task.id,
        task_type=task.task_type,
        status=task.status,  # type: ignore[arg-type]
        progress=task.progress,
        result_ref=task.result_ref,
        error=err,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )
