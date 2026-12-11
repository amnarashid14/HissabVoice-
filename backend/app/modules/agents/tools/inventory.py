"""Inventory Specialist tools: products, stock, and related sale records.

Preview tools only prepare an editable review (or answer a read query). Nothing is written
to stock or sales until the vendor presses Save, which runs ``save_reviewed_operation``.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from app.modules.agents.tools._common import runtime_from, task_command, tool_output
from app.shared.enums import CommandIntent, StockReasonCode

# --------------------------------------------------------------------------- schemas


class ProductLookupArgs(BaseModel):
    product_name: str = Field(description="Product name as the vendor said it.", max_length=200)


class NoArgs(BaseModel):
    pass


class StockChangeArgs(BaseModel):
    operation: Literal["add", "remove", "set"] = Field(
        description="add = stock received, remove = non-sale loss, set = exact recount."
    )
    product_name: str = Field(max_length=200)
    quantity: Decimal = Field(description="Quantity, or target balance for 'set'.")
    unit: str | None = Field(default=None, max_length=50)
    unit_cost: Decimal | None = Field(
        default=None, ge=Decimal("0"), description="Per-unit purchase cost for received stock."
    )
    reason_code: StockReasonCode | None = Field(
        default=None, description="Required for remove/set. Never 'sale' for a remove."
    )
    reason_note: str | None = Field(default=None, max_length=500)


class SaleArgs(BaseModel):
    product_name: str = Field(max_length=200)
    quantity: Decimal = Field(gt=Decimal("0"))
    unit: str | None = Field(default=None, max_length=50)


class SaleCorrectionArgs(BaseModel):
    product_name: str = Field(max_length=200)
    quantity: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        description="Corrected sold quantity; 0 or omitted voids the wrong sale.",
    )
    reason_note: str | None = Field(default=None, max_length=500)


class ProductListingArgs(BaseModel):
    product_name: str = Field(max_length=200)
    name_ur: str | None = Field(default=None, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    unit: str | None = Field(default=None, max_length=50)
    selling_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    opening_stock: Decimal | None = Field(default=None, ge=Decimal("0"))
    unit_cost: Decimal | None = Field(default=None, ge=Decimal("0"))
    category: str | None = Field(default=None, max_length=100)
    low_stock_threshold: Decimal | None = Field(default=None, ge=Decimal("0"))


class ProductUpdateArgs(BaseModel):
    product_name: str = Field(max_length=200)
    name_ur: str | None = Field(default=None, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    selling_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    low_stock_threshold: Decimal | None = Field(default=None, ge=Decimal("0"))


# --------------------------------------------------------------------------- helpers

_OPERATION_INTENTS = {
    "add": CommandIntent.ADD_STOCK,
    "remove": CommandIntent.REMOVE_STOCK,
    "set": CommandIntent.SET_STOCK,
}


async def _product_task(
    config: RunnableConfig,
    tool_name: str,
    intent: CommandIntent,
    args: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    runtime = runtime_from(config)
    parsed = task_command(runtime, intent, args)
    response = await runtime.workflow.run_product_task(
        command=runtime.command,
        parsed=parsed,
        context=runtime.context,
        user_id=runtime.user_id,
        resolved_product=runtime.resolved_product,
    )
    return tool_output(runtime, tool_name, args, response)


async def _portfolio_read(
    config: RunnableConfig,
    tool_name: str,
    intent: CommandIntent,
) -> tuple[str, dict[str, Any]]:
    runtime = runtime_from(config)
    parsed = task_command(runtime, intent, {})
    response = await runtime.workflow.execute_command(
        command=runtime.command,
        parsed=parsed,
        product=None,
        context=runtime.context,
        user_id=runtime.user_id,
    )
    return tool_output(runtime, tool_name, {}, response)


# --------------------------------------------------------------------------- read tools


@tool(args_schema=ProductLookupArgs, response_format="content_and_artifact")
async def check_product_stock(product_name: str, config: RunnableConfig) -> tuple[str, Any]:
    """Look up the current stock balance of one product in the active business."""
    return await _product_task(
        config, "check_product_stock", CommandIntent.CHECK_STOCK, {"product_name": product_name}
    )


@tool(args_schema=NoArgs, response_format="content_and_artifact")
async def list_low_stock_products(config: RunnableConfig) -> tuple[str, Any]:
    """List products at or below their low-stock threshold."""
    return await _portfolio_read(config, "list_low_stock_products", CommandIntent.CHECK_LOW_STOCK)


@tool(args_schema=NoArgs, response_format="content_and_artifact")
async def list_products(config: RunnableConfig) -> tuple[str, Any]:
    """List active products in the catalogue with their stock balances."""
    return await _portfolio_read(config, "list_products", CommandIntent.LIST_PRODUCTS)


@tool(args_schema=NoArgs, response_format="content_and_artifact")
async def get_inventory_summary(config: RunnableConfig) -> tuple[str, Any]:
    """Summarize the inventory: product counts, low-stock and out-of-stock items."""
    return await _portfolio_read(
        config, "get_inventory_summary", CommandIntent.GET_INVENTORY_SUMMARY
    )


# --------------------------------------------------------------------------- preview tools


@tool(args_schema=StockChangeArgs, response_format="content_and_artifact")
async def prepare_stock_change(
    operation: str,
    product_name: str,
    quantity: Decimal,
    config: RunnableConfig,
    unit: str | None = None,
    unit_cost: Decimal | None = None,
    reason_code: StockReasonCode | None = None,
    reason_note: str | None = None,
) -> tuple[str, Any]:
    """Prepare a stock-in, non-sale stock-out, or recount preview for vendor review.

    Owner-only. Does not change stock; the vendor must press Save.
    """
    args = {
        "product_name": product_name,
        "quantity": quantity,
        "unit": unit,
        "unit_cost": unit_cost,
        "reason_code": reason_code,
        "reason_note": reason_note,
    }
    return await _product_task(config, "prepare_stock_change", _OPERATION_INTENTS[operation], args)


@tool(args_schema=SaleArgs, response_format="content_and_artifact")
async def prepare_sale(
    product_name: str,
    quantity: Decimal,
    config: RunnableConfig,
    unit: str | None = None,
) -> tuple[str, Any]:
    """Prepare a customer-sale preview at the product's saved selling price.

    Shows total and expected stock. Does not record the sale until Save.
    """
    args = {"product_name": product_name, "quantity": quantity, "unit": unit}
    return await _product_task(config, "prepare_sale", CommandIntent.RECORD_SALE, args)


@tool(args_schema=SaleCorrectionArgs, response_format="content_and_artifact")
async def prepare_sale_correction(
    product_name: str,
    config: RunnableConfig,
    quantity: Decimal | None = None,
    reason_note: str | None = None,
) -> tuple[str, Any]:
    """Prepare an owner-only correction (or void) of a recorded sale.

    Finds the affected sale, asks which one when several match, and shows the stock and
    revenue reversal. Nothing changes until Save.
    """
    args = {"product_name": product_name, "quantity": quantity, "reason_note": reason_note}
    return await _product_task(
        config, "prepare_sale_correction", CommandIntent.CORRECT_SALE, args
    )


@tool(args_schema=ProductListingArgs, response_format="content_and_artifact")
async def prepare_product_listing(
    product_name: str,
    config: RunnableConfig,
    name_ur: str | None = None,
    name_en: str | None = None,
    unit: str | None = None,
    selling_price: Decimal | None = None,
    opening_stock: Decimal | None = None,
    unit_cost: Decimal | None = None,
    category: str | None = None,
    low_stock_threshold: Decimal | None = None,
) -> tuple[str, Any]:
    """Prepare a new product listing (bilingual names, unit, price, optional opening stock)."""
    args = {
        "product_name": product_name,
        "name_ur": name_ur,
        "name_en": name_en,
        "unit": unit,
        "selling_price": selling_price,
        "quantity": opening_stock,
        "unit_cost": unit_cost,
        "category": category,
        "low_stock_threshold": low_stock_threshold,
    }
    return await _product_task(config, "prepare_product_listing", CommandIntent.ADD_PRODUCT, args)


@tool(args_schema=ProductUpdateArgs, response_format="content_and_artifact")
async def prepare_product_update(
    product_name: str,
    config: RunnableConfig,
    name_ur: str | None = None,
    name_en: str | None = None,
    category: str | None = None,
    selling_price: Decimal | None = None,
    low_stock_threshold: Decimal | None = None,
) -> tuple[str, Any]:
    """Prepare a before/after preview of product detail changes (owner or manager)."""
    args = {
        "product_name": product_name,
        "name_ur": name_ur,
        "name_en": name_en,
        "category": category,
        "selling_price": selling_price,
        "low_stock_threshold": low_stock_threshold,
    }
    return await _product_task(config, "prepare_product_update", CommandIntent.UPDATE_PRODUCT, args)


# --------------------------------------------------------------------------- save tool


@tool(args_schema=NoArgs, response_format="content_and_artifact")
async def save_reviewed_operation(config: RunnableConfig) -> tuple[str, Any]:
    """Commit the vendor-reviewed operation exactly as it was previewed.

    Takes no arguments: values come from the stored review, are revalidated against
    current data, and are written atomically with the Save idempotency key.
    """
    runtime = runtime_from(config)
    assert runtime.parsed is not None and runtime.idempotency_key is not None
    response = await runtime.workflow.save_reviewed_operation(
        command=runtime.command,
        parsed=runtime.parsed,
        context=runtime.context,
        user_id=runtime.user_id,
        idempotency_key=runtime.idempotency_key,
    )
    return tool_output(runtime, "save_reviewed_operation", {}, response)


INVENTORY_PREVIEW_TOOLS = [
    check_product_stock,
    list_low_stock_products,
    list_products,
    get_inventory_summary,
    prepare_stock_change,
    prepare_sale,
    prepare_sale_correction,
    prepare_product_listing,
    prepare_product_update,
]
INVENTORY_SAVE_TOOLS = [save_reviewed_operation]
