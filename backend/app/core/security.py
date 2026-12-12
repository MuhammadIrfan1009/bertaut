from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import status

from app.core.config import Settings
from app.core.errors import AppError


def generate_guest_token() -> str:
    return f"bt_gst_{secrets.token_urlsafe(32)}"


def hash_token(token: str, secret_key: str) -> str:
    return hmac.new(
        secret_key.encode("utf-8"),
        token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def sign_download_token(report_id: str, expires_at_epoch: int, secret_key: str) -> str:
    payload = f"{report_id}:{expires_at_epoch}".encode()
    return hmac.new(secret_key.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_download_token(
    report_id: str, expires_at_epoch: int, signature: str, secret_key: str
) -> bool:
    if int(time.time()) > expires_at_epoch:
        return False
    expected = sign_download_token(report_id, expires_at_epoch, secret_key)
    return hmac.compare_digest(expected, signature)


class InMemoryRateLimiter:
    """Sliding-window rate limiter suitable for single-instance MVP monolith."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, limit: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise AppError(
                    code="RATE_LIMIT_EXCEEDED",
                    message="Terlalu banyak permintaan dalam waktu singkat. Silakan coba lagi sebentar.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    details={"retry_after_seconds": window_seconds},
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = InMemoryRateLimiter()


def enforce_rate_limit(scope: str, identifier: str, limit: int, settings: Settings) -> None:
    if settings.app_env == "test":
        # Tests can still exercise rate_limiter directly when needed; avoid flaky cross-test limits
        return
    rate_limiter.check(f"{scope}:{identifier}", limit, settings.rate_limit_window_seconds)
