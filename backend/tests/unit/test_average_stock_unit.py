"""Time-weighted average stock used for GMROI (inventory return)."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from app.modules.analytics.sales_reports import _average_stock_quantity

START = datetime(2026, 12, 7, tzinfo=UTC)
END = START + timedelta(days=7)


def _move(at: datetime, new_stock: str) -> SimpleNamespace:
    return SimpleNamespace(created_at=at, new_stock=Decimal(new_stock), id=uuid.uuid4())


def test_constant_stock_averages_to_itself() -> None:
    moves = [_move(START - timedelta(days=3), "10")]
    assert _average_stock_quantity(moves, start=START, end=END) == Decimal("10")


def test_product_created_mid_period_is_averaged_from_creation() -> None:
    created = START + timedelta(days=3)
    moves = [_move(created, "20"), _move(created + timedelta(days=2), "10")]
    # 2 days at 20, 2 days at 10, averaged over the 4 days it existed.
    assert _average_stock_quantity(moves, start=START, end=END) == Decimal("15")


def test_window_shorter_than_a_day_is_not_averaged() -> None:
    moves = [_move(END - timedelta(hours=2), "20")]
    assert _average_stock_quantity(moves, start=START, end=END) is None
