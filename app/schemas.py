"""Pydantic request/response schemas with strict validation."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


def _clean_email(value: str) -> str:
    cleaned = value.strip().lower()
    if (
        len(cleaned) > 254
        or "@" not in cleaned
        or cleaned.startswith("@")
        or cleaned.endswith("@")
        or "." not in cleaned.split("@")[-1]
        or " " in cleaned
    ):
        raise ValueError("Enter an email address in the format you@example.com.")
    return cleaned


class UserRegister(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str
    password: str = Field(min_length=8, max_length=128)

    _norm_email = field_validator("email")(_clean_email)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 2:
            raise ValueError("Please enter your full name (at least 2 characters).")
        return s


class UserLogin(BaseModel):
    email: str
    password: str = Field(min_length=1, max_length=128)

    _norm_email = field_validator("email")(_clean_email)


class OtpConfirm(BaseModel):
    email: str
    otp: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")

    _norm_email = field_validator("email")(_clean_email)


class PassengerInput(BaseModel):
    firstName: str = Field(min_length=1, max_length=100)
    lastName: str = Field(min_length=1, max_length=100)
    passport: str = Field(min_length=4, max_length=32, pattern=r"^[A-Za-z0-9-]+$")
    dob: str = Field(min_length=8, max_length=20)
    seat: str = Field(min_length=2, max_length=5, pattern=r"^\d{1,2}[A-F]$")


class BookingCreateRequest(BaseModel):
    flightId: str = Field(min_length=5, max_length=64)
    depDate: str = Field(min_length=8, max_length=20)
    flightClass: str = Field(pattern=r"^(Economy|Premium|Business)$")
    contactEmail: str
    passengers: list[PassengerInput] = Field(min_length=1, max_length=5)

    _norm_email = field_validator("contactEmail")(_clean_email)


class PriceAlertCreate(BaseModel):
    email: str
    origin: str = Field(default="Delhi (DEL)", min_length=3, max_length=100)
    dest: str = Field(default="Mumbai (BOM)", min_length=3, max_length=100)
    targetPrice: int | None = Field(default=None, ge=500, le=500_000)

    _norm_email = field_validator("email")(_clean_email)
