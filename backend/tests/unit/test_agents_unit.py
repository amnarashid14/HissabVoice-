"""Unit tests for the LangGraph orchestrator, specialist planning, and agent guardrails."""

from decimal import Decimal

import pytest

from app.modules.agents.llm import explanation_is_grounded, template_explanation
from app.modules.agents.orchestrator import build_orchestrator_graph, classify_route
from app.modules.agents.replies import compose_reply
from app.modules.agents.specialists import (
    INVENTORY_INTENTS,
    SALES_ANALYSIS_INTENTS,
    deterministic_tool_call,
    llm_choice_is_valid,
)
from app.modules.agents.tools import (
    INVENTORY_PREVIEW_TOOLS,
    INVENTORY_SAVE_TOOLS,
    SALES_ANALYSIS_TOOLS,
)
from app.modules.ai.schemas import ParsedCommand
from app.shared.enums import CommandIntent, StockReasonCode

ALL_TOOLS = INVENTORY_PREVIEW_TOOLS + INVENTORY_SAVE_TOOLS + SALES_ANALYSIS_TOOLS


@pytest.mark.unit
def test_every_actionable_intent_has_exactly_one_specialist() -> None:
    actionable = set(CommandIntent) - {CommandIntent.UNKNOWN}
    assert actionable == INVENTORY_INTENTS | SALES_ANALYSIS_INTENTS
    assert not INVENTORY_INTENTS & SALES_ANALYSIS_INTENTS


@pytest.mark.unit
@pytest.mark.parametrize(
    ("intent", "expected"),
    [
        (CommandIntent.RECORD_SALE, "inventory"),
        (CommandIntent.SET_STOCK, "inventory"),
        (CommandIntent.CHECK_LOW_STOCK, "inventory"),
        (CommandIntent.GET_SALES_REPORT, "sales_analysis"),
        (CommandIntent.GET_RESTOCK_SUGGESTIONS, "sales_analysis"),
        (CommandIntent.UNKNOWN, "clarify"),
    ],
)
def test_orchestrator_routes_by_intent(intent: CommandIntent, expected: str) -> None:
    route, question = classify_route(ParsedCommand(intent=intent), "preview")
    assert route == expected
    assert (question is not None) == (expected == "clarify")


@pytest.mark.unit
def test_orchestrator_clarifies_when_parser_is_unsure_and_save_goes_to_inventory() -> None:
    unsure = ParsedCommand(
        intent=CommandIntent.ADD_STOCK,
        needs_clarification=True,
        clarification_question="Kitna?",
    )
    assert classify_route(unsure, "preview") == ("clarify", "Kitna?")
    assert classify_route(ParsedCommand(intent=CommandIntent.RECORD_SALE), "save")[0] == (
        "inventory"
    )


@pytest.mark.unit
def test_deterministic_planner_maps_interpretation_to_tool_args() -> None:
    parsed = ParsedCommand(
        intent=CommandIntent.REMOVE_STOCK,
        product_name="Cheeni",
        quantity=Decimal("2"),
        unit="kg",
        reason_code=StockReasonCode.SPOILED,
    )
    name, args = deterministic_tool_call(parsed, "preview")
    assert name == "prepare_stock_change"
    assert args == {
        "operation": "remove",
        "product_name": "Cheeni",
        "quantity": "2",
        "unit": "kg",
        "reason_code": "spoiled",
    }
    assert deterministic_tool_call(parsed, "save") == ("save_reviewed_operation", {})
    report = ParsedCommand(intent=CommandIntent.GET_SALES_REPORT, report_period="monthly")
    assert deterministic_tool_call(report, "preview") == (
        "get_sales_report",
        {"period": "monthly", "week_start": "monday"},
    )


@pytest.mark.unit
def test_llm_tool_choice_cannot_change_the_requested_action() -> None:
    sale = ParsedCommand(intent=CommandIntent.RECORD_SALE, product_name="tea")
    inventory = {t.name for t in INVENTORY_PREVIEW_TOOLS}
    assert llm_choice_is_valid("prepare_sale", {}, sale, inventory)
    assert not llm_choice_is_valid("prepare_stock_change", {"operation": "remove"}, sale, inventory)
    assert not llm_choice_is_valid("get_sales_report", {}, sale, inventory)

    add = ParsedCommand(intent=CommandIntent.ADD_STOCK)
    assert llm_choice_is_valid("prepare_stock_change", {"operation": "add"}, add, inventory)
    assert not llm_choice_is_valid("prepare_stock_change", {"operation": "set"}, add, inventory)


@pytest.mark.unit
def test_tool_schemas_never_accept_database_ids() -> None:
    for tool in ALL_TOOLS:
        fields = set(tool.args_schema.model_json_schema().get("properties", {}))
        assert not any(field.endswith("_id") or field == "id" for field in fields), tool.name
        assert "config" not in fields, tool.name


@pytest.mark.unit
def test_orchestrator_graph_wires_specialists_and_tool_nodes() -> None:
    graph = build_orchestrator_graph("preview").get_graph(xray=1)
    nodes = set(graph.nodes)
    for expected in (
        "interpret",
        "route",
        "clarify",
        "compose",
        "inventory:plan",
        "inventory:tools",
        "sales_analysis:tools",
        "sales_analysis:explain",
    ):
        assert expected in nodes


@pytest.mark.unit
def test_narrator_rejects_invented_numbers() -> None:
    figures = {"total_revenue": "1500.00", "top_products": [{"units_sold": "12"}]}
    assert explanation_is_grounded("کل فروخت 1500.00 روپے، 12 یونٹ۔", figures)
    assert explanation_is_grounded("کل فروخت ۱۵۰۰ روپے", figures)
    assert not explanation_is_grounded("منافع 300 روپے رہا۔", figures)

    text = template_explanation(
        "sales_report",
        {
            "period": "weekly",
            "currency": "PKR",
            "total_revenue": "1500.00",
            "top_products": [{"name_ur": "چینی", "units_sold": "12"}],
        },
    )
    assert "1500.00" in text and "چینی" in text


@pytest.mark.unit
def test_compose_reply_is_urdu_for_each_status() -> None:
    assert "Save" in compose_reply({"status": "awaiting_review"})
    executed = {
        "status": "executed",
        "parsed_payload": {"execution_result": {"action": "sale_recorded"}},
    }
    assert compose_reply(executed) == "فروخت محفوظ ہو گئی۔"
    assert compose_reply(executed, "وضاحت") == "وضاحت"
