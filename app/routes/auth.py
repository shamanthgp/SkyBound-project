"""Authentication routes: signup, OTP confirm, login, logout, current user."""

from __future__ import annotations

import hmac
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from app.config import settings
from app.db import PARAM, execute_query, fetch_one, is_duplicate_error, now_ts
from app.emailer import send_otp_email
from app.schemas import OtpConfirm, UserLogin, UserRegister
from app.security import (
    _extract_token,
    clear_session_cookie,
    create_token,
    generate_otp,
    get_current_email,
    hash_password,
    needs_rehash,
    set_session_cookie,
    verify_password,
    verify_token,
)

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(user: UserRegister) -> dict:
    existing = fetch_one(f"SELECT email FROM users WHERE email = {PARAM}", (user.email,))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists.",
        )

    otp = generate_otp()
    expires_at = int(time.time()) + settings.OTP_TTL_SECONDS

    execute_query(f"DELETE FROM pending_users WHERE email = {PARAM}", (user.email,))
    execute_query(
        f"""
        INSERT INTO pending_users (email, name, password, otp, expires_at, attempts)
        VALUES ({PARAM}, {PARAM}, {PARAM}, {PARAM}, {PARAM}, 0)
        """,
        (user.email, user.name, hash_password(user.password), otp, expires_at),
    )

    emailed = send_otp_email(user.email, user.name, otp)
    payload: dict = {
        "name": user.name,
        "email": user.email,
        "emailed": emailed,
        "expiresInSeconds": settings.OTP_TTL_SECONDS,
        "message": (
            "Verification email sent. Check your inbox for the 6-digit code."
            if emailed
            else "Email delivery is not configured on this server."
        ),
    }
    if settings.DEMO_MODE and not emailed:
        payload["demoOtp"] = otp
        payload["message"] = "Demo mode: use the verification code shown below to activate your account."
    return payload


@router.post("/confirm")
def confirm(body: OtpConfirm) -> dict:
    pending = fetch_one(
        f"SELECT name, password, otp, expires_at, attempts FROM pending_users WHERE email = {PARAM}",
        (body.email,),
    )
    invalid_exc = HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Invalid or expired verification code.",
    )
    if not pending:
        raise invalid_exc
    if pending["expires_at"] < time.time() or pending["attempts"] >= settings.OTP_MAX_ATTEMPTS:
        execute_query(f"DELETE FROM pending_users WHERE email = {PARAM}", (body.email,))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This code has expired or reached max attempts. Please sign up again.",
        )
    if not hmac.compare_digest(pending["otp"], body.otp):
        execute_query(
            f"UPDATE pending_users SET attempts = attempts + 1 WHERE email = {PARAM}",
            (body.email,),
        )
        raise invalid_exc

    try:
        execute_query(
            f"INSERT INTO users (name, email, password, created_at) VALUES ({PARAM}, {PARAM}, {PARAM}, {PARAM})",
            (pending["name"], body.email, pending["password"], now_ts()),
        )
    except Exception as exc:
        if is_duplicate_error(exc):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="An account with this email address already exists.",
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create the account. Please try again.",
        ) from exc

    execute_query(f"DELETE FROM pending_users WHERE email = {PARAM}", (body.email,))
    return {
        "status": "success",
        "message": "Email verified successfully. You can now sign in.",
    }


@router.post("/login")
def login(credentials: UserLogin, request: Request, response: Response) -> dict:
    user = fetch_one(
        f"SELECT name, email, password FROM users WHERE email = {PARAM}",
        (credentials.email,),
    )
    if not user or not verify_password(credentials.password, user["password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email address or password.",
        )

    if needs_rehash(user["password"]):
        execute_query(
            f"UPDATE users SET password = {PARAM} WHERE email = {PARAM}",
            (hash_password(credentials.password), user["email"]),
        )

    token = create_token(user["email"], user["name"])
    set_session_cookie(response, request, token)
    return {
        "name": user["name"],
        "email": user["email"],
        "token": token,
    }


@router.post("/logout")
def logout(response: Response) -> dict:
    clear_session_cookie(response)
    return {"status": "success"}


@router.get("/me")
def me(email: str = Depends(get_current_email)) -> dict:
    user = fetch_one(f"SELECT name, email FROM users WHERE email = {PARAM}", (email,))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found. Please sign in again.",
        )
    return {"name": user["name"], "email": user["email"]}


@router.get("/session")
def session_info(request: Request) -> dict:
    data = verify_token(_extract_token(request) or "")
    if not data:
        return {"authenticated": False, "user": None}
    user = fetch_one(f"SELECT name, email FROM users WHERE email = {PARAM}", (data["sub"],))
    if not user:
        return {"authenticated": False, "user": None}
    return {"authenticated": True, "user": {"name": user["name"], "email": user["email"]}}
