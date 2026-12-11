"""Pydantic schemas for structured AI command interpretation."""

from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.shared.enums import CommandIntent, StockReasonCode


class ParsedCommand(BaseModel):
    """Structured command output returned by CommandParser.

    Extra fields (such as any hallucinated database IDs) are strictly ignored.
    Confidence is advisory only and never replaces validation or authorization.
    """

    model_config = ConfigDict(extra="ignore")

    intent: CommandIntent = CommandIntent.UNKNOWN
    product_name: str | None = Field(default=None, max_length=200)
    name_ur: str | None = Field(default=None, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    selling_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    category: str | None = Field(default=None, max_length=100)
    low_stock_threshold: Decimal | None = Field(default=None, ge=Decimal("0"))
    reason_code: StockReasonCode | None = None
    quantity: Decimal | None = None
    unit_cost: Decimal | None = Field(default=None, ge=Decimal("0"))
    unit: str | None = Field(default=None, max_length=50)
    language: str | None = Field(default=None, max_length=20)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    needs_clarification: bool = False
    clarification_question: str | None = Field(default=None, max_length=500)
    reason: str | None = Field(default=None, max_length=100)
    reason_note: str | None = Field(default=None, max_length=500)
    # For reason_code="other": did the stock leave as a customer sale or not?
    other_classification: Literal["sale", "non_sale"] | None = None
    report_period: str | None = Field(default=None, pattern="^(daily|weekly|monthly)$")
    week_start: str | None = Field(default=None, pattern="^(monday|saturday)$")

    @field_validator("quantity", mode="before")
    @classmethod
    def parse_decimal_quantity(cls, value: Any) -> Decimal | None:
        if value is None or value == "":
            return None
        try:
            return Decimal(str(value).strip())
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"Invalid numeric quantity: {value}") from exc

    @field_validator(
        "product_name",
        "name_ur",
        "name_en",
        "category",
        "unit",
        "language",
        "clarification_question",
        "reason",
        "reason_note",
    )
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CommandInterpretationResult(BaseModel):
    """Wrapper holding validated ParsedCommand plus diagnostic provider metadata."""

    parsed: ParsedCommand
    provider_name: str
    is_mock: bool = False
