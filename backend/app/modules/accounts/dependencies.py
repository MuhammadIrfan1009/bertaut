from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Header, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import hash_token
from app.db.base import utc_now
from app.db.session import get_db
from app.modules.accounts.security import USER_TOKEN_PREFIX, verify_user_access_token
from app.modules.applications.models import User
from app.modules.resume.models import GuestSession


@dataclass(frozen=True)
class Actor:
    user: User | None = None
    guest: GuestSession | None = None

    @property
    def is_authenticated(self) -> bool:
        return self.user is not None

    @property
    def owner_filter_kwargs(self) -> dict[str, str | None]:
        if self.user is not None:
            return {"owner_user_id": self.user.id, "guest_session_id": None}
        if self.guest is not None:
            return {"owner_user_id": None, "guest_session_id": self.guest.id}
        raise ValueError("Actor has neither user nor guest")


def extract_auth_tokens(
    authorization: str | None = Header(default=None),
    x_guest_token: str | None = Header(default=None),
) -> tuple[str | None, str | None]:
    bearer: str | None = None
    if authorization and authorization.lower().startswith("bearer "):
        bearer = authorization[7:].strip()
    return bearer, (x_guest_token.strip() if x_guest_token else None)


def get_optional_actor(
    tokens: tuple[str | None, str | None] = Depends(extract_auth_tokens),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Actor | None:
    bearer, guest_header = tokens
    if bearer and bearer.startswith(USER_TOKEN_PREFIX):
        user_id = verify_user_access_token(bearer, settings)
        if not user_id:
            raise AppError(
                code="INVALID_ACCESS_TOKEN",
                message="Token akun tidak valid atau sudah kedaluwarsa.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        user = db.get(User, user_id)
        if not user or user.deleted_at is not None:
            raise AppError(
                code="INVALID_ACCESS_TOKEN",
                message="Akun tidak ditemukan atau sudah dihapus.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        return Actor(user=user, guest=None)

    guest_token = guest_header or bearer
    if not guest_token:
        return None

    token_hash = hash_token(guest_token, settings.secret_key)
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
    return Actor(user=None, guest=guest)


def get_current_actor(actor: Actor | None = Depends(get_optional_actor)) -> Actor:
    if actor is None:
        raise AppError(
            code="GUEST_AUTH_REQUIRED",
            message="Sesi tamu atau akun diperlukan untuk mengakses fitur ini.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return actor


def get_current_user(actor: Actor = Depends(get_current_actor)) -> User:
    if actor.user is None:
        raise AppError(
            code="USER_AUTH_REQUIRED",
            message="Fitur ini memerlukan akun terdaftar. Silakan masuk terlebih dahulu.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return actor.user
