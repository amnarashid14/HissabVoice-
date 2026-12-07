"""Pydantic schemas for inventory adjustments, summaries, low-stock, and movements."""

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.shared.enums import MovementType, StockOperation, UnitCode


class StockAdjustmentRequest(BaseModel):
    product_id: uuid.UUID
    operation: StockOperation
    quantity: Decimal
    unit_code: UnitCode
    reason: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def validate_quantity_by_operation(self) -> "StockAdjustmentRequest":
        if self.operation in (StockOperation.ADD_STOCK, StockOperation.REMOVE_STOCK):
            if self.quantity <= Decimal("0"):
                raise ValueError("Quantity must be strictly positive for add_stock/remove_stock.")
        elif self.operation == StockOperation.SET_STOCK and self.quantity < Decimal("0"):
            raise ValueError("Target stock quantity cannot be negative for set_stock.")
        return self


class StockAdjustmentResponse(BaseModel):
    product_id: uuid.UUID
    product_name: str
    previous_stock: Decimal
    quantity_change: Decimal
    new_stock: Decimal
    unit_code: str
    movement_type: MovementType
    movement_id: uuid.UUID | None = None
    no_op: bool = False


class LowStockItemResponse(BaseModel):
    product_id: uuid.UUID
    name: str
    category: str | None
    unit_code: str
    current_stock: Decimal
    low_stock_threshold: Decimal


class UnitStockBucket(BaseModel):
    unit_code: str
    product_count: int
    total_stock: Decimal


class InventorySummaryResponse(BaseModel):
    total_products: int
    active_products: int
    inactive_products: int
    low_stock_count: int
    out_of_stock_count: int
    totals_by_unit: list[UnitStockBucket]


class StockMovementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    product_id: uuid.UUID
    product_name: str | None = None
    unit_code: str | None = None
    user_id: uuid.UUID
    voice_command_id: uuid.UUID | None
    movement_type: MovementType
    quantity_change: Decimal
    previous_stock: Decimal
    new_stock: Decimal
    reason: str | None
    created_at: datetime
