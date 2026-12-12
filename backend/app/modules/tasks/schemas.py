from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel


class TaskErrorPayload(BaseModel):
    code: str
    message: str
    details: Any = None


class TaskStatusResponse(BaseModel):
    task_id: str
    task_type: str
    status: Literal["queued", "running", "completed", "failed"]
    progress: int
    result_ref: dict[str, Any] | None = None
    error: TaskErrorPayload | None = None
    created_at: datetime
    updated_at: datetime


class TaskAcceptedResponse(BaseModel):
    task_id: str
    status: Literal["queued", "running", "completed", "failed"]
    status_url: str
