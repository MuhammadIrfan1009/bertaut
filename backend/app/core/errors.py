from __future__ import annotations

from typing import Any

from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_request_id


class ErrorEnvelope(BaseModel):
    code: str
    message: str
    details: Any = None
    request_id: str | None = None


class AppError(Exception):
    """Domain/API exception that serializes to the blueprint error envelope."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


def _build_error_payload(
    code: str,
    message: str,
    details: Any = None,
    request: Request | None = None,
) -> dict[str, Any]:
    req_id = getattr(request.state, "request_id", None) if request else None
    if not req_id:
        req_id = get_request_id()
    return ErrorEnvelope(
        code=code,
        message=message,
        details=details,
        request_id=req_id,
    ).model_dump()


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=_build_error_payload(
            code=exc.code,
            message=exc.message,
            details=exc.details,
            request=request,
        ),
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = f"HTTP_{exc.status_code}"
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    details = None if isinstance(exc.detail, str) else exc.detail
    return JSONResponse(
        status_code=exc.status_code,
        content=_build_error_payload(
            code=code,
            message=message,
            details=details,
            request=request,
        ),
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=_build_error_payload(
            code="VALIDATION_ERROR",
            message="Input validation failed",
            details=exc.errors(),
            request=request,
        ),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=_build_error_payload(
            code="INTERNAL_SERVER_ERROR",
            message="An unexpected internal error occurred",
            details=None,
            request=request,
        ),
    )
