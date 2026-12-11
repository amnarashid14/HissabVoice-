"""Bounded specialist agents built as LangGraph subgraphs.

Each specialist runs ``plan -> tools -> finalize`` (the Sales Analysis Specialist adds an
``explain`` step). ``plan`` emits exactly one tool call, either deterministically from the
orchestrator's interpretation or, when ``AGENT_PLANNER=llm``, from a tool-calling LLM whose
choice is checked against the orchestrator's intent. ``tools`` is a LangGraph ``ToolNode``
limited to that specialist's tool set.
"""

from __future__ import annotations

import uuid
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode

from app.core.config import get_settings
from app.core.logging import get_logger
from app.modules.agents import llm as agent_llm
from app.modules.agents.runtime import get_runtime
from app.modules.agents.state import OrchestratorState
from app.modules.agents.tools import (
    INVENTORY_PREVIEW_TOOLS,
    INVENTORY_SAVE_TOOLS,
    SALES_ANALYSIS_TOOLS,
)
from app.modules.ai.schemas import ParsedCommand
from app.shared.enums import CommandIntent

logger = get_logger(__name__)

INVENTORY = "inventory"
SALES_ANALYSIS = "sales_analysis"

# Which intents each tool may serve. Used to plan deterministically and to reject an LLM
# tool choice that would change what the vendor asked for.
TOOL_INTENTS: dict[str, frozenset[CommandIntent]] = {
    "check_product_stock": frozenset({CommandIntent.CHECK_STOCK}),
    "list_low_stock_products": frozenset({CommandIntent.CHECK_LOW_STOCK}),
    "list_products": frozenset({CommandIntent.LIST_PRODUCTS}),
    "get_inventory_summary": frozenset({CommandIntent.GET_INVENTORY_SUMMARY}),
    "prepare_stock_change": frozenset(
        {CommandIntent.ADD_STOCK, CommandIntent.REMOVE_STOCK, CommandIntent.SET_STOCK}
    ),
    "prepare_sale": frozenset({CommandIntent.RECORD_SALE}),
    "prepare_sale_correction": frozenset({CommandIntent.CORRECT_SALE}),
    "prepare_product_listing": frozenset({CommandIntent.ADD_PRODUCT}),
    "prepare_product_update": frozenset({CommandIntent.UPDATE_PRODUCT}),
    "get_sales_report": frozenset({CommandIntent.GET_SALES_REPORT}),
    "get_restock_suggestions": frozenset({CommandIntent.GET_RESTOCK_SUGGESTIONS}),
}
_OPERATION_BY_INTENT = {
    CommandIntent.ADD_STOCK: "add",
    CommandIntent.REMOVE_STOCK: "remove",
    CommandIntent.SET_STOCK: "set",
}

INVENTORY_INTENTS = frozenset().union(
    *(TOOL_INTENTS[t.name] for t in INVENTORY_PREVIEW_TOOLS)
)
SALES_ANALYSIS_INTENTS = frozenset().union(
    *(TOOL_INTENTS[t.name] for t in SALES_ANALYSIS_TOOLS)
)

SPECIALIST_PROMPTS = {
    INVENTORY: (
        "You are the Inventory Specialist for a shop's record-keeping app. Call exactly one "
        "tool that carries out the vendor's request as interpreted by the orchestrator. "
        "Do not change the requested action. Copy product names, quantities, units, prices, "
        "and reasons from the interpretation; never invent missing values or IDs."
    ),
    SALES_ANALYSIS: (
        "You are the Sales Analysis Specialist. Call exactly one tool to fetch the "
        "deterministic report or restock suggestions the vendor asked for. Never compute "
        "figures yourself."
    ),
}


def _drop_none(values: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in values.items() if v is not None}


def deterministic_tool_call(parsed: ParsedCommand, phase: str) -> tuple[str, dict[str, Any]]:
    """Map the orchestrator's interpretation onto one specialist tool call."""
    if phase == "save":
        return "save_reviewed_operation", {}
    intent = parsed.intent
    quantity = str(parsed.quantity) if parsed.quantity is not None else None
    if intent in _OPERATION_BY_INTENT:
        return "prepare_stock_change", _drop_none(
            {
                "operation": _OPERATION_BY_INTENT[intent],
                "product_name": parsed.product_name or "",
                "quantity": quantity or "0",
                "unit": parsed.unit,
                "unit_cost": str(parsed.unit_cost) if parsed.unit_cost is not None else None,
                "reason_code": parsed.reason_code.value if parsed.reason_code else None,
                "reason_note": parsed.reason_note or parsed.reason,
            }
        )
    if intent == CommandIntent.RECORD_SALE:
        return "prepare_sale", _drop_none(
            {"product_name": parsed.product_name or "", "quantity": quantity, "unit": parsed.unit}
        )
    if intent == CommandIntent.CORRECT_SALE:
        return "prepare_sale_correction", _drop_none(
            {
                "product_name": parsed.product_name or "",
                "quantity": quantity,
                "reason_note": parsed.reason_note or parsed.reason,
            }
        )
    if intent == CommandIntent.ADD_PRODUCT:
        return "prepare_product_listing", _drop_none(
            {
                "product_name": parsed.product_name or "",
                "name_ur": parsed.name_ur,
                "name_en": parsed.name_en,
                "unit": parsed.unit,
                "selling_price": (
                    str(parsed.selling_price) if parsed.selling_price is not None else None
                ),
                "opening_stock": quantity,
                "unit_cost": str(parsed.unit_cost) if parsed.unit_cost is not None else None,
                "category": parsed.category,
                "low_stock_threshold": (
                    str(parsed.low_stock_threshold)
                    if parsed.low_stock_threshold is not None
                    else None
                ),
            }
        )
    if intent == CommandIntent.UPDATE_PRODUCT:
        return "prepare_product_update", _drop_none(
            {
                "product_name": parsed.product_name or "",
                "name_ur": parsed.name_ur,
                "name_en": parsed.name_en,
                "category": parsed.category,
                "selling_price": (
                    str(parsed.selling_price) if parsed.selling_price is not None else None
                ),
                "low_stock_threshold": (
                    str(parsed.low_stock_threshold)
                    if parsed.low_stock_threshold is not None
                    else None
                ),
            }
        )
    if intent == CommandIntent.CHECK_STOCK:
        return "check_product_stock", {"product_name": parsed.product_name or ""}
    if intent == CommandIntent.GET_SALES_REPORT:
        args = {"period": parsed.report_period or "weekly"}
        if parsed.week_start is not None:
            args["week_start"] = parsed.week_start
        return "get_sales_report", args
    simple = {
        CommandIntent.CHECK_LOW_STOCK: "list_low_stock_products",
        CommandIntent.LIST_PRODUCTS: "list_products",
        CommandIntent.GET_INVENTORY_SUMMARY: "get_inventory_summary",
        CommandIntent.GET_RESTOCK_SUGGESTIONS: "get_restock_suggestions",
    }
    if intent in simple:
        return simple[intent], {}
    raise ValueError(f"No specialist tool serves intent '{intent.value}'.")


def llm_choice_is_valid(
    tool_name: str,
    args: dict[str, Any],
    parsed: ParsedCommand,
    allowed: set[str],
) -> bool:
    """Accept an LLM tool call only if it serves the intent the orchestrator classified."""
    if tool_name not in allowed or parsed.intent not in TOOL_INTENTS.get(tool_name, frozenset()):
        return False
    if tool_name == "prepare_stock_change":
        return args.get("operation") == _OPERATION_BY_INTENT.get(parsed.intent)
    return True


async def _llm_tool_call(
    model: BaseChatModel,
    specialist: str,
    tools: list[BaseTool],
    transcript: str | None,
    parsed: ParsedCommand,
) -> tuple[str, dict[str, Any]] | None:
    bound = model.bind_tools(tools, tool_choice="any")
    interpretation = parsed.model_dump(
        mode="json",
        exclude={"confidence", "needs_clarification", "clarification_question"},
        exclude_none=True,
    )
    reply = await bound.ainvoke(
        [
            SystemMessage(content=SPECIALIST_PROMPTS[specialist]),
            HumanMessage(
                content=(
                    f"Vendor request: {transcript or ''}\n"
                    f"Orchestrator interpretation: {interpretation}"
                )
            ),
        ]
    )
    calls = getattr(reply, "tool_calls", None) or []
    if len(calls) != 1:
        return None
    return calls[0]["name"], dict(calls[0].get("args") or {})


def _make_plan_node(specialist: str, tools: list[BaseTool], phase: str):
    allowed = {t.name for t in tools}

    async def plan(state: OrchestratorState, config: RunnableConfig) -> dict[str, Any]:
        runtime = get_runtime(config)
        assert runtime.parsed is not None
        name, args = deterministic_tool_call(runtime.parsed, phase)
        planner = "deterministic"

        settings = get_settings()
        if phase == "preview" and settings.agent_planner == "llm":
            model = agent_llm.build_chat_model(settings)
            if model is not None:
                try:
                    choice = await _llm_tool_call(
                        model, specialist, tools, runtime.command.transcript, runtime.parsed
                    )
                except Exception:  # noqa: BLE001 - fall back to the deterministic plan
                    logger.warning("LLM tool planning failed; using deterministic plan")
                    choice = None
                if choice and llm_choice_is_valid(choice[0], choice[1], runtime.parsed, allowed):
                    name, args = choice
                    planner = "llm"
                elif choice:
                    runtime.record("planner_rejected", specialist=specialist, tool=choice[0])

        if name not in allowed:
            raise ValueError(f"Tool '{name}' is not available to the {specialist} specialist.")
        runtime.record("plan", specialist=specialist, planner=planner, tool=name)
        call = {"name": name, "args": args, "id": f"call_{uuid.uuid4().hex[:12]}"}
        return {
            "messages": [AIMessage(content="", tool_calls=[call])],
            "planner": planner,
            "tool_name": name,
        }

    return plan


async def finalize(state: OrchestratorState) -> dict[str, Any]:
    """Lift the structured tool artifact (the command outcome) into graph state."""
    for message in reversed(state.get("messages") or []):
        if isinstance(message, ToolMessage):
            artifact = message.artifact if isinstance(message.artifact, dict) else None
            return {"tool_result": artifact, "response": artifact}
    return {}


async def explain(state: OrchestratorState, config: RunnableConfig) -> dict[str, Any]:
    """Optionally explain deterministic figures in Urdu; never alters the figures."""
    runtime = get_runtime(config)
    response = state.get("response") or {}
    if response.get("status") != "executed" or not get_settings().agent_explanations_enabled:
        return {}
    result = (response.get("parsed_payload") or {}).get("execution_result") or {}
    if state.get("tool_name") == "get_sales_report":
        kind, figures = "sales_report", agent_llm.sales_report_figures(result)
    elif state.get("tool_name") == "get_restock_suggestions":
        kind, figures = "restock", agent_llm.restock_figures(result)
    else:
        return {}
    text, source = await agent_llm.explain_in_urdu(
        kind, figures, agent_llm.build_chat_model()
    )
    runtime.record("explain", source=source)
    return {"explanation_ur": text}


def build_specialist_graph(specialist: str, phase: str) -> CompiledStateGraph:
    if specialist == INVENTORY:
        tools = INVENTORY_SAVE_TOOLS if phase == "save" else INVENTORY_PREVIEW_TOOLS
    elif specialist == SALES_ANALYSIS:
        tools = SALES_ANALYSIS_TOOLS
    else:
        raise ValueError(f"Unknown specialist '{specialist}'.")

    graph = StateGraph(OrchestratorState)
    graph.add_node("plan", _make_plan_node(specialist, tools, phase))
    graph.add_node("tools", ToolNode(tools, handle_tool_errors=False))
    graph.add_node("finalize", finalize)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "tools")
    graph.add_edge("tools", "finalize")
    if specialist == SALES_ANALYSIS:
        graph.add_node("explain", explain)
        graph.add_edge("finalize", "explain")
        graph.add_edge("explain", END)
    else:
        graph.add_edge("finalize", END)
    return graph.compile(name=f"{specialist}_specialist_{phase}")
