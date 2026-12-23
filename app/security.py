"""Password hashing, HMAC-signed tokens, and session cookie helpers (stdlib only)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from fastapi import HTTPException, Request, Response, status

from app.config import settings


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        settings.PBKDF2_ROUNDS,
    ).hex()
    return f"pbkdf2${settings.PBKDF2_ROUNDS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    if stored.startswith("pbkdf2$"):
        parts = stored.split("$")
        if len(parts) == 4:
            _, rounds_str, salt, digest = parts
            rounds = int(rounds_str)
        elif len(parts) == 3:
            # Backward-compatibility with v1 hashes (default 200,000 rounds)
            _, salt, digest = parts
            rounds = 200_000
        else:
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            rounds,
        ).hex()
        return hmac.compare_digest(candidate, digest)
    # Legacy plaintext row upgrade support
    return hmac.compare_digest(password.encode("utf-8"), stored.encode("utf-8"))


def needs_rehash(stored: str) -> bool:
    if not stored.startswith("pbkdf2$"):
        return True
    parts = stored.split("$")
    if len(parts) == 4:
        return int(parts[1]) < settings.PBKDF2_ROUNDS
    return True


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def create_token(email: str, name: str = "") -> str:
    payload_obj = {
        "sub": email,
        "name": name,
        "exp": int(time.time()) + settings.TOKEN_TTL_SECONDS,
        "iat": int(time.time()),
    }
    payload = _b64encode(json.dumps(payload_obj, separators=(",", ":")).encode("utf-8"))
    sig = _b64encode(
        hmac.new(settings.SECRET_KEY.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest()
    )
    return f"{payload}.{sig}"


def verify_token(token: str) -> dict | None:
    if not token or "." not in token:
        return None
    payload, _, sig = token.partition(".")
    expected = _b64encode(
        hmac.new(settings.SECRET_KEY.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest()
    )
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(_b64decode(payload))
        if not isinstance(data, dict) or data.get("exp", 0) < time.time():
            return None
        sub = data.get("sub")
        if not isinstance(sub, str) or not sub:
            return None
        return data
    except (ValueError, TypeError):
        return None


def _is_https_request(request: Request) -> bool:
    if settings.FORCE_SECURE_COOKIES:
        return True
    proto = request.headers.get("x-forwarded-proto", "")
    return request.url.scheme == "https" or proto.split(",")[0].strip() == "https"


def set_session_cookie(response: Response, request: Request, token: str) -> None:
    secure = _is_https_request(request)
    cookie_name = settings.SESSION_COOKIE_NAME if secure else "skybound_session"
    response.set_cookie(
        key=cookie_name,
        value=token,
        max_age=settings.TOKEN_TTL_SECONDS,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    for name in (settings.SESSION_COOKIE_NAME, "skybound_session"):
        response.delete_cookie(key=name, path="/", samesite="lax")


def _extract_token(request: Request) -> str | None:
    # Prefer Authorization header for API clients, fall back to HttpOnly cookie for browsers
    auth_header = request.headers.get("authorization", "")
    if auth_header:
        scheme, _, bearer = auth_header.partition(" ")
        if scheme.lower() == "bearer" and bearer.strip():
            return bearer.strip()
    return (
        request.cookies.get(settings.SESSION_COOKIE_NAME)
        or request.cookies.get("skybound_session")
    )


def get_current_email(request: Request) -> str:
    token = _extract_token(request)
    data = verify_token(token or "")
    if not data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Please sign in again.",
        )
    return data["sub"]


def generate_otp() -> str:
    return f"{secrets.randbelow(900_000) + 100_000}"


def generate_conf_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    suffix = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"SB-{suffix}"
