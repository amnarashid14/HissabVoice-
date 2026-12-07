"""Pydantic schemas for unit-safe inventory and command analytics."""

from decimal import Decimal

from pydantic import BaseModel

from app.modules.inventory.schemas import (
    InventorySummaryResponse,
    StockMovementResponse,
)
from app.shared.enums import MovementType


class CommandStatsSummary(BaseModel):
    total_commands: int
    executed_commands: int
    pending_commands: int
    failed_commands: int
    cancelled_commands: int


class AnalyticsOverviewResponse(BaseModel):
    inventory: InventorySummaryResponse
    commands: CommandStatsSummary
    movements_last_30_days: int


class MovementReportBucket(BaseModel):
    movement_type: MovementType
    unit_code: str
    movement_count: int
    net_quantity_change: Decimal
    total_absolute_quantity: Decimal


class MovementReportResponse(BaseModel):
    days: int
    buckets: list[MovementReportBucket]
    recent_movements: list[StockMovementResponse]
