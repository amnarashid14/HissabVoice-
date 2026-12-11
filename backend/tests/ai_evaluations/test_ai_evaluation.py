"""AI command parser evaluation and provider safety tests (Milestone 6)."""

import json
import os
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from app.core.exceptions import ExternalProviderError
from app.modules.ai.provider import CloudHttpCommandParser, MockCommandParser
from app.modules.ai.schemas import ParsedCommand
from app.modules.ai.service import CommandParserService

_DATASET_PATH = Path(__file__).parent / "dataset.json"
_EVAL_CASES = json.loads(_DATASET_PATH.read_text(encoding="utf-8"))
_MOCK_CASES = [c for c in _EVAL_CASES if c.get("mock_supported", True)]

# Each intent must reach exactly this orchestrator route and specialist tool.
_EXPECTED_ROUTING = {
    "add_stock": ("inventory", "prepare_stock_change"),
    "remove_stock": ("inventory", "prepare_stock_change"),
    "set_stock": ("inventory", "prepare_stock_change"),
    "record_sale": ("inventory", "prepare_sale"),
    "correct_sale": ("inventory", "prepare_sale_correction"),
    "add_product": ("inventory", "prepare_product_listing"),
    "update_product": ("inventory", "prepare_product_update"),
    "check_stock": ("inventory", "check_product_stock"),
    "check_low_stock": ("inventory", "list_low_stock_products"),
    "list_products": ("inventory", "list_products"),
    "get_inventory_summary": ("inventory", "get_inventory_summary"),
    "get_sales_report": ("sales_analysis", "get_sales_report"),
    "get_restock_suggestions": ("sales_analysis", "get_restock_suggestions"),
}


def _assert_matches_case(parsed: ParsedCommand, case: dict) -> None:
    assert parsed.intent.value == case["expected_intent"]
    assert parsed.needs_clarification is case["expected_needs_clarification"]
    if case["expected_product_contains"] is not None:
        assert parsed.product_name is not None
        assert case["expected_product_contains"].casefold() in parsed.product_name.casefold()
    if case["expected_quantity"] is not None:
        assert parsed.quantity == Decimal(case["expected_quantity"])
    if case["expected_unit"] is not None:
        assert parsed.unit == case["expected_unit"]
    if case.get("expected_report_period"):
        assert parsed.report_period == case["expected_report_period"]
    if case.get("expected_reason_code"):
        assert parsed.reason_code is not None
        assert parsed.reason_code.value == case["expected_reason_code"]


@pytest.mark.ai_eval
@pytest.mark.parametrize("case", _MOCK_CASES, ids=[c["id"] for c in _MOCK_CASES])
async def test_mock_command_parser_multilingual_eval(case: dict) -> None:
    service = CommandParserService(parser=MockCommandParser())
    result = await service.interpret_transcript(case["transcript"])
    parsed = result.parsed

    assert result.is_mock is True
    _assert_matches_case(parsed, case)
    if case["expected_quantity"] is None and case["expected_intent"] not in (
        "update_product",
    ):
        assert parsed.quantity is None
    assert parsed.intent.value == case["expected_intent"]


@pytest.mark.ai_eval
@pytest.mark.parametrize("case", _EVAL_CASES, ids=[c["id"] for c in _EVAL_CASES])
def test_orchestrator_routes_every_eval_case(case: dict) -> None:
    """The expected interpretation of every case reaches the right specialist and tool."""
    from app.modules.agents.orchestrator import classify_route
    from app.modules.agents.specialists import deterministic_tool_call

    parsed = ParsedCommand(
        intent=case["expected_intent"],
        product_name=case["expected_product_contains"],
        quantity=case["expected_quantity"],
        unit=case["expected_unit"],
        needs_clarification=case["expected_needs_clarification"],
        report_period=case.get("expected_report_period"),
    )
    route, _ = classify_route(parsed, "preview")
    if case["expected_needs_clarification"] or case["expected_intent"] == "unknown":
        assert route == "clarify"
        return
    expected_route, expected_tool = _EXPECTED_ROUTING[case["expected_intent"]]
    assert route == expected_route
    assert deterministic_tool_call(parsed, "preview")[0] == expected_tool


def test_eval_dataset_covers_every_intent_and_language() -> None:
    intents = {c["expected_intent"] for c in _EVAL_CASES}
    assert set(_EXPECTED_ROUTING) <= intents
    assert {"ur", "ur-Latn", "en"} <= {c["expected_language"] for c in _EVAL_CASES}


_LIVE = os.environ.get("HISSAB_LIVE_EVAL") == "1"


@pytest.mark.ai_eval
@pytest.mark.skipif(not _LIVE, reason="set HISSAB_LIVE_EVAL=1 to evaluate the real LLM")
async def test_live_llm_eval_accuracy() -> None:
    """Run every case against the configured LLM (Groq / OpenRouter) and report accuracy.

    Usage: HISSAB_LIVE_EVAL=1 LLM_PROVIDER=groq GROQ_API_KEY=... pytest -m ai_eval -s
    """
    from app.core.config import get_settings
    from app.modules.ai.provider import build_command_parser

    service = CommandParserService(parser=build_command_parser(get_settings()))
    failures: list[str] = []
    for case in _EVAL_CASES:
        try:
            result = await service.interpret_transcript(case["transcript"])
            _assert_matches_case(result.parsed, case)
        except AssertionError:
            failures.append(f"{case['id']}: got {result.parsed.model_dump(exclude_none=True)}")
        except Exception as exc:  # noqa: BLE001 - report provider errors per case
            failures.append(f"{case['id']}: {type(exc).__name__}: {exc}")
    accuracy = 1 - len(failures) / len(_EVAL_CASES)
    print(f"\nLive LLM eval accuracy: {accuracy:.0%} ({len(_EVAL_CASES)} cases)")
    for line in failures:
        print("  FAIL", line)
    assert accuracy >= 0.85, failures


@pytest.mark.unit
def test_parsed_command_strips_untrusted_database_ids() -> None:
    raw = {
        "intent": "add_stock",
        "product_name": "sugar",
        "quantity": "10",
        "unit": "packet",
        "business_id": "00000000-0000-0000-0000-000000000001",
        "product_id": "00000000-0000-0000-0000-000000000002",
        "confidence": 0.99,
    }
    parsed = ParsedCommand.model_validate(raw)
    assert not hasattr(parsed, "business_id")
    assert not hasattr(parsed, "product_id")
    assert parsed.quantity == Decimal("10")


@pytest.mark.unit
async def test_cloud_http_command_parser_parses_json_and_handles_failures() -> None:
    def _ok_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "intent": "add_stock",
                                    "product_name": "Sugar",
                                    "quantity": "10",
                                    "unit": "packet",
                                    "language": "en",
                                    "confidence": 0.96,
                                    "needs_clarification": False,
                                }
                            )
                        }
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(_ok_handler)) as http_client:
        parser = CloudHttpCommandParser(
            base_url="https://api.example.com/v1",
            api_key="test-key",
            http_client=http_client,
        )
        parsed = await parser.interpret("Add 10 packets of sugar")
        assert parsed.intent.value == "add_stock"
        assert parsed.quantity == Decimal("10")

    unconfigured = CloudHttpCommandParser(base_url="", api_key="")
    with pytest.raises(ExternalProviderError):
        await unconfigured.interpret("Add 10 packets of sugar")
