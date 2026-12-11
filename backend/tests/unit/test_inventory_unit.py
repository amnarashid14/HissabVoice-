"""Unit tests for Milestone 4 inventory validation, Decimal precision, and idempotency hashing."""

import uuid
from decimal import Decimal

import pytest

from app.modules.inventory.schemas import StockAdjustmentRequest
from app.modules.inventory.service import compute_request_hash
from app.shared.enums import StockOperation, StockReasonCode, UnitCode


@pytest.mark.unit
def test_stock_adjustment_schema_rejects_invalid_quantities() -> None:
    prod_id = uuid.uuid4()

    with pytest.raises(ValueError, match="strictly positive"):
        StockAdjustmentRequest(
            product_id=prod_id,
            operation=StockOperation.ADD_STOCK,
            quantity=Decimal("0"),
            unit_code=UnitCode.KG,
            unit_cost=Decimal("100"),
        )

    with pytest.raises(ValueError, match="strictly positive"):
        StockAdjustmentRequest(
            product_id=prod_id,
            operation=StockOperation.REMOVE_STOCK,
            quantity=Decimal("-2"),
            unit_code=UnitCode.KG,
            reason_code=StockReasonCode.SPOILED,
        )

    with pytest.raises(ValueError, match="cannot be negative"):
        StockAdjustmentRequest(
            product_id=prod_id,
            operation=StockOperation.SET_STOCK,
            quantity=Decimal("-1"),
            unit_code=UnitCode.KG,
            reason_code=StockReasonCode.COUNT_CORRECTION,
        )

    # Zero is permitted for set_stock
    valid_set = StockAdjustmentRequest(
        product_id=prod_id,
        operation=StockOperation.SET_STOCK,
        quantity=Decimal("0"),
        unit_code=UnitCode.KG,
        reason_code=StockReasonCode.COUNT_CORRECTION,
    )
    assert valid_set.quantity == Decimal("0")

    # Stock corrections must carry a non-sale reason
    with pytest.raises(ValueError, match="reason_code is required"):
        StockAdjustmentRequest(
            product_id=prod_id,
            operation=StockOperation.REMOVE_STOCK,
            quantity=Decimal("1"),
            unit_code=UnitCode.KG,
        )


@pytest.mark.unit
def test_request_hash_is_deterministic_regardless_of_key_order() -> None:
    h1 = compute_request_hash({"a": "1", "b": "2"})
    h2 = compute_request_hash({"b": "2", "a": "1"})
    h3 = compute_request_hash({"a": "1", "b": "3"})
    assert h1 == h2
    assert h1 != h3
