from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ReportAcceptedResponse(BaseModel):
    report_id: str
    task_id: str
    status: Literal["queued", "running", "completed", "failed"]
    status_url: str


class ReportDownloadResponse(BaseModel):
    report_id: str
    download_url: str
    expires_at: datetime
