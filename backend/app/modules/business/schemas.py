"""Pydantic schemas for business and membership management."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.modules.auth.schemas import normalize_phone
from app.shared.enums import BusinessRole


class BusinessCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    business_type: str | None = Field(default=None, max_length=100)
    description: str | None = None
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    default_currency: str | None = Field(default=None, min_length=3, max_length=3)
    timezone: str | None = Field(default=None, max_length=60)
    report_week_start: str = Field(default="monday", pattern="^(monday|saturday)$")

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Business name must be at least 2 characters.")
        return cleaned

    @field_validator("country_code", "default_currency")
    @classmethod
    def uppercase_iso(cls, value: str | None) -> str | None:
        return value.strip().upper() if value is not None else None


class BusinessUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    business_type: str | None = Field(default=None, max_length=100)
    description: str | None = None
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    default_currency: str | None = Field(default=None, min_length=3, max_length=3)
    timezone: str | None = Field(default=None, max_length=60)
    report_week_start: str | None = Field(default=None, pattern="^(monday|saturday)$")

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Business name must be at least 2 characters.")
        return cleaned

    @field_validator("country_code", "default_currency")
    @classmethod
    def uppercase_iso(cls, value: str | None) -> str | None:
        return value.strip().upper() if value is not None else None


class AddMemberRequest(BaseModel):
    user_id: uuid.UUID | None = None
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    role: BusinessRole = BusinessRole.STAFF

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> str | None:
        return str(value).strip().lower() if value is not None else None

    @field_validator("phone")
    @classmethod
    def clean_phone(cls, value: str | None) -> str | None:
        return normalize_phone(value)

    @model_validator(mode="after")
    def require_user_lookup(self) -> "AddMemberRequest":
        if not self.user_id and not self.email and not self.phone:
            raise ValueError("Provide user_id, email, or phone to add a member.")
        return self


class BusinessResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    business_type: str | None
    description: str | None
    country_code: str | None
    default_currency: str | None
    timezone: str | None
    report_week_start: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class BusinessMembershipResponse(BaseModel):
    business: BusinessResponse
    role: BusinessRole


class BusinessMemberResponse(BaseModel):
    id: uuid.UUID
    business_id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str | None
    phone: str | None
    role: BusinessRole
    is_active: bool
    created_at: datetime
