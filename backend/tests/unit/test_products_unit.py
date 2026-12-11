"""Unit tests for Milestone 3 product normalization and fuzzy matching."""

import uuid
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.modules.products.service import FuzzyProductMatcher, ProductService


def _fake_product(name: str, aliases: list[str] | None = None) -> SimpleNamespace:
    alias_objs = [
        SimpleNamespace(normalized_alias=ProductService.normalize_product_name(a))
        for a in (aliases or [])
    ]
    return SimpleNamespace(
        id=uuid.uuid4(),
        name=name,
        name_ur=None,
        name_en=name,
        normalized_name=ProductService.normalize_product_name(name),
        current_stock=Decimal("0"),
        aliases=alias_objs,
    )


@pytest.mark.unit
def test_product_name_normalization() -> None:
    assert ProductService.normalize_product_name("  Basmati   Rice ") == "basmati rice"
    assert ProductService.normalize_product_name("چینی ") == "چینی"


@pytest.mark.unit
def test_fuzzy_matcher_detects_ambiguous_oil_products() -> None:
    matcher = FuzzyProductMatcher()
    products = [
        _fake_product("Cooking Oil", ["Tel", "تیل"]),
        _fake_product("Mustard Oil", ["Sarson Ka Tel"]),
        _fake_product("White Sugar", ["Cheeni"]),
    ]

    candidates = matcher.find_candidates("oil", products)
    names = [c.product.name for c in candidates]
    assert "Cooking Oil" in names
    assert "Mustard Oil" in names
    assert "White Sugar" not in names


@pytest.mark.unit
def test_fuzzy_matcher_handles_minor_typo() -> None:
    matcher = FuzzyProductMatcher()
    products = [_fake_product("Sugar", ["Cheeni"]), _fake_product("Tea", ["Chai"])]

    candidates = matcher.find_candidates("shugar", products)
    assert len(candidates) >= 1
    assert candidates[0].product.name == "Sugar"
