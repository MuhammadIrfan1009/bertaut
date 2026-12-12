from __future__ import annotations

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.modules.accounts.dependencies import get_current_user
from app.modules.accounts.schemas import (
    AccountDeleteResponse,
    AuthResponse,
    CareerProfileUpdateRequest,
    GuestTransferRequest,
    GuestTransferResponse,
    LoginRequest,
    MeResponse,
    RegisterRequest,
    WorkspaceOverviewResponse,
)
from app.modules.accounts.service import (
    delete_account_and_data,
    get_me,
    get_workspace_overview,
    login_user,
    register_user,
    transfer_guest_data_to_user,
    update_profile,
)
from app.modules.applications.models import User

router = APIRouter(tags=["accounts-and-workspace"])


@router.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def post_register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    return register_user(db, settings, payload)


@router.post("/auth/login", response_model=AuthResponse)
def post_login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    return login_user(db, settings, payload)


@router.get("/auth/me", response_model=MeResponse)
def get_current_account(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MeResponse:
    return get_me(db, user)


@router.patch("/account/profile", response_model=MeResponse)
def patch_account_profile(
    payload: CareerProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MeResponse:
    return update_profile(db, user, payload)


@router.post("/account/transfer-guest-data", response_model=GuestTransferResponse)
def post_transfer_guest_data(
    payload: GuestTransferRequest,
    x_guest_token: str | None = Header(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GuestTransferResponse:
    return transfer_guest_data_to_user(
        db=db,
        settings=settings,
        user=user,
        payload=payload,
        header_guest_token=x_guest_token,
    )


@router.get("/workspace", response_model=WorkspaceOverviewResponse)
def get_workspace(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceOverviewResponse:
    return get_workspace_overview(db, user)


@router.delete("/account/data", response_model=AccountDeleteResponse)
def delete_account_data(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AccountDeleteResponse:
    return delete_account_and_data(db, settings, user)
