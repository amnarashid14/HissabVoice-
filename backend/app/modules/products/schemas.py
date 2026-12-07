"""Pydantic schemas for products and product aliases."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.shared.enums import UnitCode


class ProductCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    sku: str | None = Field(default=None, max_length=100)
    description: str | None = None
    unit_code: UnitCode
    initial_stock: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    low_stock_threshold: Decimal | None = Field(default=None, ge=Decimal("0"))
    purchase_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    selling_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    aliases: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Product name is required.")
        return cleaned

    @field_validator("sku", "category")
    @classmethod
    def clean_optional_str(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ProductUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    sku: str | None = Field(default=None, max_length=100)
    description: str | None = None
    unit_code: UnitCode | None = None
    low_stock_threshold: Decimal | None = Field(default=None, ge=Decimal("0"))
    purchase_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    selling_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Product name cannot be empty.")
        return cleaned

    @field_validator("sku", "category")
    @classmethod
    def clean_optional_str(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ProductAliasCreateRequest(BaseModel):
    alias: str = Field(min_length=1, max_length=200)
    language: str | None = Field(default=None, max_length=20)

    @field_validator("alias")
    @classmethod
    def clean_alias(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Alias cannot be empty.")
        return cleaned


class ProductAliasResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    product_id: uuid.UUID
    alias: str
    normalized_alias: str
    language: str | None
    created_at: datetime


class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    name: str
    category: str | None
    sku: str | None
    description: str | None
    unit_code: str
    current_stock: Decimal
    low_stock_threshold: Decimal | None
    purchase_price: Decimal | None
    selling_price: Decimal | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    aliases: list[ProductAliasResponse] = Field(default_factory=list)
