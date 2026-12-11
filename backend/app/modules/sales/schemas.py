"""Request and response schemas for explicit customer sales."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.shared.enums import UnitCode


class SaleCreateRequest(BaseModel):
    product_id: uuid.UUID
    quantity: Decimal = Field(gt=Decimal("0"))
    unit_code: UnitCode


class SaleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    product_id: uuid.UUID
    product_name_ur: str
    product_name_en: str
    unit_code: str
    quantity: Decimal
    unit_price: Decimal
    total_amount: Decimal
    currency: str
    created_at: datetime
    stock_after: Decimal | None = None


class SaleCorrectionRequest(BaseModel):
    corrected_quantity: Decimal = Field(
        ge=Decimal("0"), description="New sold quantity; 0 voids the sale."
    )
    reason_note: str | None = Field(default=None, max_length=500)
