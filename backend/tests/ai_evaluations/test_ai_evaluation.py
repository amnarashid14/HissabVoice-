"""AI command parser evaluation and provider safety tests (Milestone 6)."""

import json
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


@pytest.mark.ai_eval
@pytest.mark.parametrize("case", _EVAL_CASES, ids=[c["id"] for c in _EVAL_CASES])
async def test_mock_command_parser_multilingual_eval(case: dict) -> None:
    service = CommandParserService(parser=MockCommandParser())
    result = await service.interpret_transcript(case["transcript"])
    parsed = result.parsed

    assert result.is_mock is True
    assert parsed.intent.value == case["expected_intent"]
    assert parsed.needs_clarification is case["expected_needs_clarification"]

    if case["expected_product_contains"] is not None:
        assert parsed.product_name is not None
        assert case["expected_product_contains"].casefold() in parsed.product_name.casefold()

    if case["expected_quantity"] is not None:
        assert parsed.quantity == Decimal(case["expected_quantity"])
    else:
        assert parsed.quantity is None

    if case["expected_unit"] is not None:
        assert parsed.unit == case["expected_unit"]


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
