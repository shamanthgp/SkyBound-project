"""Centralized environment-based configuration for SkyBound.

Uses only the Python standard library so zero extra config packages are required.
Automatically loads key=value pairs from a local `.env` file if present (without
overriding already-exported environment variables).
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"


def _load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    try:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        pass


_load_dotenv(BASE_DIR / ".env")


def _bool_env(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _normalize_database_url(url: str | None) -> str | None:
    if not url:
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    # Heroku / older Render / Railway sometimes emit postgres://
    if cleaned.startswith("postgres://"):
        return "postgresql://" + cleaned[len("postgres://"):]
    return cleaned


class Settings:
    """Runtime settings read from environment variables."""

    APP_NAME: str = "SkyBound"
    APP_VERSION: str = "2.0.0"

    ENVIRONMENT: str = os.environ.get("ENVIRONMENT", "development").strip().lower()
    IS_PROD: bool = ENVIRONMENT == "production" or bool(
        os.environ.get("RENDER")
        or os.environ.get("RAILWAY_ENVIRONMENT")
        or os.environ.get("FLY_APP_NAME")
    )

    DATABASE_URL: str | None = _normalize_database_url(os.environ.get("DATABASE_URL"))
    IS_POSTGRES: bool = DATABASE_URL is not None
    SQLITE_PATH: str = os.environ.get("SQLITE_PATH", str(BASE_DIR / "skybound.db"))

    # Auth & session security
    _raw_secret: str | None = os.environ.get("SECRET_KEY", "").strip() or None
    SECRET_KEY_CONFIGURED: bool = _raw_secret is not None
    SECRET_KEY: str = _raw_secret or secrets.token_hex(32)
    TOKEN_TTL_SECONDS: int = int(os.environ.get("TOKEN_TTL_SECONDS", 60 * 60 * 24 * 7))
    SESSION_COOKIE_NAME: str = "__Host-skybound_session" if IS_PROD else "skybound_session"
    OTP_TTL_SECONDS: int = int(os.environ.get("OTP_TTL_SECONDS", 10 * 60))
    OTP_MAX_ATTEMPTS: int = int(os.environ.get("OTP_MAX_ATTEMPTS", 5))
    PBKDF2_ROUNDS: int = int(os.environ.get("PBKDF2_ROUNDS", 200_000))

    # Email / SMTP
    SMTP_HOST: str = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip()
    SMTP_PORT: int = int(os.environ.get("SMTP_PORT", "587"))
    SMTP_USER: str | None = os.environ.get("SMTP_USER", "").strip() or None
    SMTP_PASSWORD: str | None = os.environ.get("SMTP_PASSWORD", "").strip() or None
    SMTP_FROM: str | None = os.environ.get("SMTP_FROM", "").strip() or SMTP_USER

    # Optional developer/demo convenience: when true and SMTP is unset,
    # signup returns the OTP in the API payload and logs it so previews work
    # without configuring an email server.
    DEMO_MODE: bool = _bool_env("DEMO_MODE", default=False)

    # CORS allowlist (comma-separated origins). Empty = same-origin only.
    CORS_ORIGINS: list[str] = [
        origin.strip()
        for origin in os.environ.get("CORS_ORIGINS", "").split(",")
        if origin.strip()
    ]

    # Trust HTTPS proxy headers when hosted on Render/Railway/Fly
    FORCE_SECURE_COOKIES: bool = _bool_env("FORCE_SECURE_COOKIES", default=IS_PROD)

    def startup_warnings(self) -> list[str]:
        warnings: list[str] = []
        if not self.SECRET_KEY_CONFIGURED:
            warnings.append(
                "SECRET_KEY is not set: using an ephemeral key. Sessions will reset on restart. "
                "Set SECRET_KEY in your environment."
            )
        if not self.IS_POSTGRES and self.IS_PROD:
            warnings.append(
                "DATABASE_URL is not set in production: using SQLite on local disk. "
                "Mount a persistent volume (SQLITE_PATH) or set DATABASE_URL to PostgreSQL."
            )
        if not self.SMTP_USER or not self.SMTP_PASSWORD:
            mode = "DEMO_MODE enabled (OTP returned in signup response)" if self.DEMO_MODE else "OTPs logged to stdout only"
            warnings.append(f"SMTP_USER/SMTP_PASSWORD not configured: {mode}.")
        return warnings


settings = Settings()
