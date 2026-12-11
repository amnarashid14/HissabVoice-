"""Integration tests for voice/text commands routed through the LangGraph orchestrator.

Flow under test (docs/system-architecture-and-flows.md section 5): the orchestrator
interprets the request, routes it to the Inventory or Sales Analysis specialist agent, the
agent calls one tool, and nothing is written until the vendor presses Save.
"""

from decimal import Decimal

import pytest
from httpx import AsyncClient

from tests.integration.helpers import create_product


async def _setup_business_with_catalog(client: AsyncClient) -> dict[str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Cmd Vendor",
            "email": "cmd@example.com",
            "password": "Password123!",
        },
    )
    token = reg.json()["access_token"]
    biz = await client.post(
        "/api/v1/businesses",
        json={"name": "Lahore Mart", "business_type": "retail"},
        headers={"Authorization": f"Bearer {token}"},
    )
    biz_id = biz.json()["business"]["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Business-Id": biz_id}

    products = [
        {
            "name": "Sugar",
            "name_ur": "چینی",
            "name_en": "Sugar",
            "unit_code": "kg",
            "initial_stock": "10",
            "purchase_price": "120",
            "selling_price": "150",
            "low_stock_threshold": "5",
            "aliases": ["Cheeni"],
        },
        {
            "name": "Cooking Oil",
            "name_ur": "کوکنگ آئل",
            "name_en": "Cooking Oil",
            "unit_code": "litre",
            "initial_stock": "8",
            "purchase_price": "500",
            "selling_price": "560",
        },
        {
            "name": "Mustard Oil",
            "name_ur": "سرسوں کا تیل",
            "name_en": "Mustard Oil",
            "unit_code": "litre",
            "initial_stock": "4",
            "purchase_price": "450",
            "selling_price": "520",
        },
    ]
    for index, product in enumerate(products):
        await create_product(client, headers, product, f"seed-product-{index:04d}")
    return headers


def _agent(command: dict) -> dict:
    return command["parsed_payload"]["agent"]


@pytest.mark.integration
async def test_voice_stock_in_goes_through_inventory_agent_review_and_save(
    client: AsyncClient,
) -> None:
    headers = await _setup_business_with_catalog(client)

    # 1. Urdu voice -> orchestrator -> Inventory Specialist -> prepare_stock_change.
    urdu_bytes = "MOCK_TRANSCRIPT:چینی میں پانچ کلو شامل کر دو۔".encode()
    voice_resp = await client.post(
        "/api/v1/voice/commands",
        files={"audio": ("urdu.webm", urdu_bytes, "audio/webm")},
        headers=headers,
    )
    assert voice_resp.status_code == 200, voice_resp.text
    cmd = voice_resp.json()
    assert cmd["intent"] == "add_stock"
    # Restock needs a unit cost, so the specialist asks instead of guessing.
    assert cmd["status"] == "needs_clarification"
    agent = _agent(cmd)
    assert agent["route"] == "inventory"
    assert agent["tool"] == "prepare_stock_change"
    assert agent["planner"] == "deterministic"
    assert agent["reply_ur"]

    # 2. Vendor edits the interpreted fields on the review screen.
    review = await client.put(
        f"/api/v1/commands/{cmd['id']}/review",
        json={
            "parsed": {
                "intent": "add_stock",
                "product_name": "چینی",
                "quantity": "5",
                "unit": "kg",
                "unit_cost": "125",
            }
        },
        headers=headers,
    )
    assert review.status_code == 200, review.text
    reviewed = review.json()
    assert reviewed["status"] == "awaiting_review"
    assert Decimal(reviewed["parsed_payload"]["review"]["stock_after"]) == Decimal("15")

    # Preview never mutates stock.
    products = (await client.get("/api/v1/products", headers=headers)).json()["items"]
    sugar = next(p for p in products if p["name"] == "Sugar")
    assert Decimal(sugar["current_stock"]) == Decimal("10")

    # 3. Save -> orchestrator (save phase) -> save_reviewed_operation tool.
    save_headers = {**headers, "Idempotency-Key": "save-sugar-0001"}
    saved = await client.post(f"/api/v1/commands/{cmd['id']}/save", headers=save_headers)
    assert saved.status_code == 200, saved.text
    saved_cmd = saved.json()
    assert saved_cmd["status"] == "executed"
    assert Decimal(saved_cmd["parsed_payload"]["execution_result"]["new_stock"]) == Decimal(
        "15"
    )
    assert _agent(saved_cmd)["phase"] == "save"
    assert _agent(saved_cmd)["tool"] == "save_reviewed_operation"
    assert len(saved_cmd["parsed_payload"]["agent_history"]) == 3

    # 4. Retrying Save with the same key does not add stock twice.
    retry = await client.post(f"/api/v1/commands/{cmd['id']}/save", headers=save_headers)
    assert retry.status_code == 200
    products = (await client.get("/api/v1/products", headers=headers)).json()["items"]
    sugar = next(p for p in products if p["name"] == "Sugar")
    assert Decimal(sugar["current_stock"]) == Decimal("15")


@pytest.mark.integration
async def test_sale_preview_and_save_records_sale_through_inventory_agent(
    client: AsyncClient,
) -> None:
    headers = await _setup_business_with_catalog(client)

    resp = await client.post(
        "/api/v1/commands/text",
        json={"text": "Sold 2 kg Cheeni"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    cmd = resp.json()
    assert cmd["status"] == "awaiting_review", cmd
    assert _agent(cmd)["tool"] == "prepare_sale"
    sale_preview = cmd["parsed_payload"]["review"]["sale"]
    assert Decimal(sale_preview["total_amount"]) == Decimal("300.00")

    saved = await client.post(
        f"/api/v1/commands/{cmd['id']}/save",
        headers={**headers, "Idempotency-Key": "save-sale-0001"},
    )
    assert saved.status_code == 200, saved.text
    result = saved.json()["parsed_payload"]["execution_result"]
    assert result["action"] == "sale_recorded"
    assert _agent(saved.json())["reply_ur"] == "فروخت محفوظ ہو گئی۔"

    sales = (await client.get("/api/v1/sales", headers=headers)).json()
    assert sales["total"] == 1


@pytest.mark.integration
async def test_read_queries_route_to_the_right_specialist(client: AsyncClient) -> None:
    headers = await _setup_business_with_catalog(client)

    stock = await client.post(
        "/api/v1/commands/text",
        json={"text": "How much Cheeni is left?"},
        headers=headers,
    )
    assert stock.status_code == 200, stock.text
    stock_cmd = stock.json()
    assert stock_cmd["status"] == "executed"
    assert _agent(stock_cmd)["route"] == "inventory"
    assert _agent(stock_cmd)["tool"] == "check_product_stock"
    assert "موجودہ اسٹاک" in _agent(stock_cmd)["reply_ur"]

    low = await client.post(
        "/api/v1/commands/text", json={"text": "Show low stock items"}, headers=headers
    )
    assert low.status_code == 200
    assert _agent(low.json())["tool"] == "list_low_stock_products"

    report = await client.post(
        "/api/v1/commands/text", json={"text": "weekly sales report"}, headers=headers
    )
    assert report.status_code == 200, report.text
    report_cmd = report.json()
    assert report_cmd["status"] == "executed"
    agent = _agent(report_cmd)
    assert agent["route"] == "sales_analysis"
    assert agent["tool"] == "get_sales_report"
    assert agent["explanation_ur"]
    assert agent["reply_ur"] == agent["explanation_ur"]
    assert any(step["step"] == "explain" for step in agent["steps"])

    restock = await client.post(
        "/api/v1/commands/text", json={"text": "restock suggestion"}, headers=headers
    )
    assert restock.status_code == 200, restock.text
    assert _agent(restock.json())["route"] == "sales_analysis"
    assert _agent(restock.json())["tool"] == "get_restock_suggestions"


@pytest.mark.integration
async def test_unknown_intent_is_clarified_by_orchestrator(client: AsyncClient) -> None:
    headers = await _setup_business_with_catalog(client)
    resp = await client.post(
        "/api/v1/commands/text", json={"text": "hello there"}, headers=headers
    )
    assert resp.status_code == 200
    cmd = resp.json()
    assert cmd["status"] == "needs_clarification"
    assert _agent(cmd)["route"] == "clarify"
    assert _agent(cmd)["tool"] is None


@pytest.mark.integration
async def test_new_product_listing_requires_confirmation_review_and_save(
    client: AsyncClient,
) -> None:
    headers = await _setup_business_with_catalog(client)

    cmd_resp = await client.post(
        "/api/v1/commands/text",
        json={"text": "Add 5 packets of tea"},
        headers=headers,
    )
    assert cmd_resp.status_code == 200
    cmd = cmd_resp.json()
    # Bilingual names and price are required, so the agent asks rather than inventing them.
    assert cmd["status"] == "needs_clarification"

    review = await client.put(
        f"/api/v1/commands/{cmd['id']}/review",
        json={
            "parsed": {
                "intent": "add_stock",
                "product_name": "tea",
                "name_ur": "چائے",
                "name_en": "Tea",
                "quantity": "5",
                "unit": "packet",
                "unit_cost": "200",
                "selling_price": "250",
            }
        },
        headers=headers,
    )
    assert review.status_code == 200, review.text
    assert review.json()["status"] == "awaiting_confirmation"

    confirmed = await client.post(
        f"/api/v1/commands/{cmd['id']}/confirm", json={"confirmed": True}, headers=headers
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "awaiting_review"

    saved = await client.post(
        f"/api/v1/commands/{cmd['id']}/save",
        headers={**headers, "Idempotency-Key": "save-tea-00001"},
    )
    assert saved.status_code == 200, saved.text
    result = saved.json()["parsed_payload"]["execution_result"]
    assert result["action"] == "product_created"
    assert Decimal(result["current_stock"]) == Decimal("5")

    # Decline path cancels without creating anything.
    cmd2 = (
        await client.post(
            "/api/v1/commands/text", json={"text": "Add 3 boxes of soap"}, headers=headers
        )
    ).json()
    cancel = await client.post(f"/api/v1/commands/{cmd2['id']}/cancel", headers=headers)
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "cancelled"
    listed = (await client.get("/api/v1/products", headers=headers)).json()["items"]
    names = [p["name"] for p in listed]
    assert "soap" not in [n.casefold() for n in names]


@pytest.mark.integration
async def test_ambiguous_product_is_clarified_then_handled_by_inventory_agent(
    client: AsyncClient,
) -> None:
    headers = await _setup_business_with_catalog(client)

    ambig_resp = await client.post(
        "/api/v1/commands/text",
        json={"text": "Add 5 litre of oil"},
        headers=headers,
    )
    assert ambig_resp.status_code == 200
    cmd = ambig_resp.json()
    assert cmd["status"] == "needs_clarification"
    assert "Cooking Oil" in cmd["clarification_message"]
    assert "Mustard Oil" in cmd["clarification_message"]

    clarify_resp = await client.post(
        f"/api/v1/commands/{cmd['id']}/clarify",
        json={"answer": "I mean Cooking Oil"},
        headers=headers,
    )
    assert clarify_resp.status_code == 200, clarify_resp.text
    clarified = clarify_resp.json()
    # Product is now resolved from the stored candidates; the agent asks for the cost.
    assert clarified["status"] == "needs_clarification"
    assert "cost" in clarified["clarification_message"]
    assert _agent(clarified)["tool"] == "prepare_stock_change"

    hist_resp = await client.get("/api/v1/commands/history", headers=headers)
    assert hist_resp.status_code == 200
    # Three seed product forms plus this voice command.
    assert hist_resp.json()["total"] == 4


class _FakeToolCallingModel:
    """Stands in for a tool-calling chat model; returns a fixed tool call and text."""

    def __init__(self, tool_name: str, args: dict, narration: str = "") -> None:
        self.tool_name = tool_name
        self.args = args
        self.narration = narration

    def bind_tools(self, tools, tool_choice=None):  # noqa: ANN001
        return self

    async def ainvoke(self, messages):  # noqa: ANN001
        from langchain_core.messages import AIMessage

        if self.narration:
            return AIMessage(content=self.narration)
        return AIMessage(
            content="",
            tool_calls=[{"name": self.tool_name, "args": self.args, "id": "call_fake"}],
        )


@pytest.mark.integration
async def test_llm_planner_tool_call_is_used_only_when_it_matches_the_intent(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.config import get_settings
    from app.modules.agents import llm as agent_llm

    headers = await _setup_business_with_catalog(client)
    monkeypatch.setattr(get_settings(), "agent_planner", "llm")

    # A matching LLM tool call is executed by the ToolNode.
    monkeypatch.setattr(
        agent_llm,
        "build_chat_model",
        lambda settings=None: _FakeToolCallingModel(
            "prepare_sale", {"product_name": "Cheeni", "quantity": "1"}
        ),
    )
    resp = await client.post(
        "/api/v1/commands/text", json={"text": "Sold 1 kg Cheeni"}, headers=headers
    )
    assert resp.status_code == 200, resp.text
    agent = _agent(resp.json())
    assert agent["planner"] == "llm"
    assert agent["tool"] == "prepare_sale"
    assert resp.json()["status"] == "awaiting_review"

    # An LLM call that would turn a sale into a stock removal is rejected.
    monkeypatch.setattr(
        agent_llm,
        "build_chat_model",
        lambda settings=None: _FakeToolCallingModel(
            "prepare_stock_change",
            {"operation": "remove", "product_name": "Cheeni", "quantity": "1"},
        ),
    )
    resp = await client.post(
        "/api/v1/commands/text", json={"text": "Sold 1 kg Cheeni"}, headers=headers
    )
    agent = _agent(resp.json())
    assert agent["planner"] == "deterministic"
    assert agent["tool"] == "prepare_sale"
    assert any(step["step"] == "planner_rejected" for step in agent["steps"])


@pytest.mark.integration
async def test_llm_explanation_with_invented_numbers_falls_back_to_template(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.modules.agents import llm as agent_llm

    headers = await _setup_business_with_catalog(client)
    monkeypatch.setattr(
        agent_llm,
        "build_chat_model",
        lambda settings=None: _FakeToolCallingModel("", {}, narration="منافع 98765 روپے رہا۔"),
    )
    resp = await client.post(
        "/api/v1/commands/text", json={"text": "weekly sales report"}, headers=headers
    )
    assert resp.status_code == 200, resp.text
    agent = _agent(resp.json())
    assert "98765" not in agent["explanation_ur"]
    assert {"step": "explain", "source": "template"} in agent["steps"]


@pytest.mark.integration
async def test_agent_reply_can_be_spoken(client: AsyncClient) -> None:
    headers = await _setup_business_with_catalog(client)
    cmd = (
        await client.post(
            "/api/v1/commands/text", json={"text": "How much Cheeni is left?"}, headers=headers
        )
    ).json()
    speech = await client.get(f"/api/v1/commands/{cmd['id']}/speech", headers=headers)
    assert speech.status_code == 200
    assert speech.headers["content-type"] == "audio/wav"
    assert speech.headers["x-tts-provider"] == "mock_tts"

    direct = await client.post(
        "/api/v1/voice/speech", json={"text": "سلام"}, headers=headers
    )
    assert direct.status_code == 200
