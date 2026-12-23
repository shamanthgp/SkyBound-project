"""Transactional email helper using Python stdlib SMTP."""

from __future__ import annotations

import html
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.config import settings


def send_otp_email(to_email: str, name: str, otp: str) -> bool:
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        print(
            f"[SMTP UNCONFIGURED] Verification OTP for {to_email}: {otp}"
        )
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = settings.SMTP_FROM or settings.SMTP_USER
        msg["To"] = to_email
        msg["Subject"] = "Verify your SkyBound account"

        safe_name = html.escape(name)
        text_body = (
            f"Hello {name},\n\n"
            f"Your 6-digit SkyBound verification code is: {otp}\n\n"
            f"This code expires in {settings.OTP_TTL_SECONDS // 60} minutes.\n"
            f"If you did not request this, you can safely ignore this email.\n\n"
            f"Safe travels,\nThe SkyBound Team\n"
        )
        html_body = (
            f"<div style=\"font-family:Inter,system-ui,sans-serif;max-width:480px;margin:0 auto;padding:24px;color:#0f172a;\">"
            f"<h2 style=\"margin:0 0 12px;color:#0b192c;\">Verify your SkyBound email</h2>"
            f"<p style=\"margin:0 0 16px;\">Hello {safe_name}, enter this 6-digit code to finish creating your account:</p>"
            f"<div style=\"font-size:28px;font-weight:700;letter-spacing:0.35em;background:#f1f5f9;padding:16px 20px;border-radius:10px;text-align:center;color:#0066cc;\">{otp}</div>"
            f"<p style=\"margin:16px 0 0;font-size:13px;color:#64748b;\">This code expires in {settings.OTP_TTL_SECONDS // 60} minutes.</p>"
            f"</div>"
        )
        msg.attach(MIMEText(text_body, "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.sendmail(msg["From"], to_email, msg.as_string())
        return True
    except Exception as exc:
        print(f"[SMTP ERROR] Failed to send OTP email to {to_email}: {exc}")
        return False
