from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from app.core.config import Settings

USER_TOKEN_PREFIX = "bt_usr_"
DEFAULT_USER_TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000
    ).hex()
    return f"pbkdf2_sha256$200000${salt}${digest}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    if not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    iterations = int(parts[1])
    salt = parts[2]
    expected_hex = parts[3]
    computed = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations
    ).hex()
    return hmac.compare_digest(computed, expected_hex)


def create_user_access_token(
    user_id: str,
    settings: Settings,
    ttl_seconds: int = DEFAULT_USER_TOKEN_TTL_SECONDS,
) -> str:
    now = int(time.time())
    payload = {"sub": user_id, "iat": now, "exp": now + ttl_seconds}
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(
        settings.secret_key.encode("utf-8"), b64.encode("ascii"), hashlib.sha256
    ).hexdigest()
    return f"{USER_TOKEN_PREFIX}{b64}.{sig}"


def verify_user_access_token(token: str, settings: Settings) -> str | None:
    if not token.startswith(USER_TOKEN_PREFIX):
        return None
    body = token[len(USER_TOKEN_PREFIX) :]
    if "." not in body:
        return None
    b64, sig = body.split(".", 1)
    expected_sig = hmac.new(
        settings.secret_key.encode("utf-8"), b64.encode("ascii"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None
    padded = b64 + "=" * (-len(b64) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("exp", 0)) <= int(time.time()):
        return None
    sub = payload.get("sub")
    return str(sub) if sub else None
