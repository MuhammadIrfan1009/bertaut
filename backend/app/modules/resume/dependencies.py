from __future__ import annotations

from fastapi import Depends, Header, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import hash_token
from app.db.base import utc_now
from app.db.session import get_db
from app.modules.resume.models import GuestSession


def extract_bearer_or_guest_token(
    authorization: str | None = Header(default=None),
    x_guest_token: str | None = Header(default=None),
) -> str | None:
    if x_guest_token:
        return x_guest_token.strip()
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def get_current_guest_session(
    token: str | None = Depends(extract_bearer_or_guest_token),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GuestSession:
    if not token:
        raise AppError(
            code="GUEST_AUTH_REQUIRED",
            message="Sesi tamu diperlukan untuk mengakses fitur ini.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    token_hash = hash_token(token, settings.secret_key)
    guest = db.query(GuestSession).filter(GuestSession.token_hash == token_hash).one_or_none()
    if not guest:
        raise AppError(
            code="INVALID_GUEST_SESSION",
            message="Token sesi tamu tidak valid.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if guest.expires_at <= utc_now():
        raise AppError(
            code="GUEST_SESSION_EXPIRED",
            message="Sesi tamu telah kedaluwarsa. Silakan buat sesi baru.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    return guest
