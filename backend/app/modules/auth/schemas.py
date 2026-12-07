"""Pydantic schemas for authentication endpoints."""

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

_PHONE_CLEAN_RE = re.compile(r"[\s\-()]+")
_PHONE_VALID_RE = re.compile(r"^\+?[0-9]{7,20}$")


def normalize_phone(value: str | None) -> str | None:
    """Normalize phone number formatting and validate digit count."""
    if value is None:
        return None
    cleaned = _PHONE_CLEAN_RE.sub("", value.strip())
    if not cleaned:
        return None
    if not _PHONE_VALID_RE.match(cleaned):
        raise ValueError("Phone number must contain 7 to 20 digits (optional leading '+').")
    return cleaned


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> str | None:
        return str(value).strip().lower() if value is not None else None

    @field_validator("phone")
    @classmethod
    def clean_phone(cls, value: str | None) -> str | None:
        return normalize_phone(value)

    @model_validator(mode="after")
    def require_identifier(self) -> "RegisterRequest":
        if not self.email and not self.phone:
            raise ValueError("At least one login identifier (email or phone) is required.")
        return self


class LoginRequest(BaseModel):
    identifier: str | None = Field(default=None, min_length=3, max_length=255)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    password: str = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def resolve_identifier(self) -> "LoginRequest":
        if self.identifier:
            self.identifier = self.identifier.strip()
        elif self.email:
            self.identifier = str(self.email).strip().lower()
        elif self.phone:
            cleaned = normalize_phone(self.phone)
            if cleaned is None:
                raise ValueError("A valid login identifier is required.")
            self.identifier = cleaned
        else:
            raise ValueError("Provide identifier, email, or phone to log in.")
        return self


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(min_length=16, max_length=512)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: str | None
    phone: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class AuthResponse(TokenResponse):
    user: UserResponse
