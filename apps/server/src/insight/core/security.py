from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

import jwt
from fastapi import Response
from pwdlib import PasswordHash

from insight.core.config import Settings

_password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password, password_hash)
    except Exception:
        return False


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: UUID,
    global_role: str,
    settings: Settings,
) -> tuple[str, int]:
    expires_seconds = settings.access_token_expire_minutes * 60
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": global_role,
        "typ": "access",
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_seconds)).timestamp()),
    }
    token = jwt.encode(payload, settings.auth_secret_key, algorithm="HS256")
    return token, expires_seconds


def decode_access_token(token: str, settings: Settings) -> dict[str, Any] | None:
    try:
        decoded: dict[str, Any] = jwt.decode(
            token,
            settings.auth_secret_key,
            algorithms=["HS256"],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
        )
    except jwt.PyJWTError:
        return None
    if decoded.get("typ") != "access" or not isinstance(decoded.get("sub"), str):
        return None
    return decoded


def _as_samesite(value: str) -> Literal["lax", "strict", "none"]:
    if value == "strict":
        return "strict"
    if value == "none":
        return "none"
    return "lax"


def set_refresh_cookie(
    response: Response,
    refresh_token: str,
    settings: Settings,
) -> None:
    max_age = settings.refresh_token_expire_days * 24 * 60 * 60
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=_as_samesite(settings.cookie_samesite),
        path="/api/v1/auth",
    )


def clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=_as_samesite(settings.cookie_samesite),
        path="/api/v1/auth",
    )
