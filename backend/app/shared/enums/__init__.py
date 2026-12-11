"""Shared domain enumerations used across Hissab Voice modules."""

from enum import StrEnum


class BusinessRole(StrEnum):
    """Supported member roles within a vendor business."""

    OWNER = "owner"
    MANAGER = "manager"
    STAFF = "staff"


class UnitCode(StrEnum):
    """Initial supported base units for products."""

    PIECE = "piece"
    PACKET = "packet"
    BOX = "box"
    KG = "kg"
    GRAM = "gram"
    LITRE = "litre"
    ML = "ml"
    DOZEN = "dozen"


class MovementType(StrEnum):
    """Immutable inventory ledger movement types."""

    STOCK_IN = "stock_in"
    STOCK_OUT = "stock_out"
    STOCK_SET = "stock_set"
    OPENING_BALANCE = "opening_balance"


class StockOperation(StrEnum):
    """Allowed inventory stock adjustment operations."""

    ADD_STOCK = "add_stock"
    REMOVE_STOCK = "remove_stock"
    SET_STOCK = "set_stock"


class StockReasonCode(StrEnum):
    """Structured reasons that keep non-sale stock movement out of sales reports."""

    RESTOCK = "restock"
    SALE = "sale"
    ENTRY_MISTAKE = "entry_mistake"
    HOUSEHOLD_USE = "household_use"
    SPOILED = "spoiled"
    EXPIRED = "expired"
    COUNT_CORRECTION = "count_correction"
    OTHER = "other"
    OPENING_BALANCE = "opening_balance"


class CommandStatus(StrEnum):
    """Lifecycle states for voice/text command orchestration."""

    RECEIVED = "received"
    TRANSCRIBED = "transcribed"
    PARSED = "parsed"
    NEEDS_CLARIFICATION = "needs_clarification"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    AWAITING_REVIEW = "awaiting_review"
    EXECUTED = "executed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class CommandIntent(StrEnum):
    """Supported structured intents returned by the CommandParser."""

    ADD_PRODUCT = "add_product"
    ADD_STOCK = "add_stock"
    RECORD_SALE = "record_sale"
    REMOVE_STOCK = "remove_stock"
    SET_STOCK = "set_stock"
    CHECK_STOCK = "check_stock"
    CHECK_LOW_STOCK = "check_low_stock"
    LIST_PRODUCTS = "list_products"
    UPDATE_PRODUCT = "update_product"
    GET_INVENTORY_SUMMARY = "get_inventory_summary"
    GET_SALES_REPORT = "get_sales_report"
    GET_RESTOCK_SUGGESTIONS = "get_restock_suggestions"
    CORRECT_SALE = "correct_sale"
    UNKNOWN = "unknown"
