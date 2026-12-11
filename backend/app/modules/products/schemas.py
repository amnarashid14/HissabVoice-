"""Pydantic schemas for products and product aliases."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
    model_validator,
)

from app.shared.enums import UnitCode


class ProductCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    name_ur: str = Field(min_length=1, max_length=200)
    name_en: str = Field(min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    sku: str | None = Field(default=None, max_length=100)
    description: str | None = None
    unit_code: UnitCode
    initial_stock: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    low_stock_threshold: Decimal | None = Field(default=None, ge=Decimal("0"))
    purchase_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    selling_price: Decimal = Field(ge=Decimal("0"))
    aliases: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Product name is required.")
        return cleaned

    @model_validator(mode="after")
    def validate_bilingual_names_and_opening_cost(self) -> "ProductCreateRequest":
        self.name_ur = self.name_ur.strip()
        self.name_en = self.name_en.strip()
        if not self.name_ur or not self.name_en:
            raise ValueError("Both Urdu and English product names are required.")
        if self.initial_stock > Decimal("0") and self.purchase_price is None:
            raise ValueError("purchase_price is required when opening stock is greater than zero.")
        return self

    @field_validator("sku", "category")
    @classmethod
    def clean_optional_str(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ProductUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    name_ur: str | None = Field(default=None, min_length=1, max_length=200)
    name_en: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    sku: str | None = Field(default=None, max_length=100)
    description: str | None = None
    unit_code: UnitCode | None = None
    low_stock_threshold: Decimal | None = Field(default=None, ge=Decimal("0"))
    purchase_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    selling_price: Decimal | None = Field(default=None, ge=Decimal("0"))

    @field_validator("name", "name_ur", "name_en")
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
    name_ur: str
    name_en: str
    category: str | None
    sku: str | None
    description: str | None
    unit_code: str
    current_stock: Decimal
    low_stock_threshold: Decimal | None
    purchase_price: Decimal | None
    selling_price: Decimal | None
    is_active: bool
    archived_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    aliases: list[ProductAliasResponse] = Field(default_factory=list)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def recovery_deadline(self) -> datetime | None:
        """Last moment a zero-stock product can be restocked as the same product."""
        if self.is_active or self.archived_at is None:
            return None
        return self.archived_at + timedelta(days=30)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def lifecycle_state(self) -> str:
        """active, archived (inside the 30-day window) or removed (history only)."""
        deadline = self.recovery_deadline
        if self.is_active:
            return "active"
        if deadline is not None and deadline < datetime.now(UTC):
            return "removed"
        return "archived"
