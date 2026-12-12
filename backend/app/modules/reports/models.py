from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import GUID, Base, UTCDateTime, new_uuid, utc_now


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(GUID(), primary_key=True, default=new_uuid)
    analysis_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("analyses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    file_key: Mapped[str] = mapped_column(String(512), nullable=False)
    format: Mapped[str] = mapped_column(String(16), nullable=False, default="pdf")
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)
