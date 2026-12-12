from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import GUID, Base, JSONType, UTCDateTime, new_uuid, utc_now


class AsyncTask(Base):
    __tablename__ = "async_tasks"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    owner_guest_session_id: Mapped[str | None] = mapped_column(GUID(), nullable=True, index=True)
    owner_user_id: Mapped[str | None] = mapped_column(GUID(), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    result_ref: Mapped[dict[str, Any] | None] = mapped_column(JSONType(), nullable=True)
    error_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONType(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )
