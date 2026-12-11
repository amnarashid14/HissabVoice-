"""Main orchestrator graph: interpret -> route -> specialist agent -> compose reply.

                    ┌──────────────┐
          START ──▶ │  interpret   │  LLM adapter turns the transcript into ParsedCommand
                    └──────┬───────┘
                           ▼
                    ┌──────────────┐
                    │    route     │  intent -> inventory | sales_analysis | clarify
                    └──────┬───────┘
          ┌────────────────┼──────────────────┐
          ▼                ▼                  ▼
   inventory_specialist  sales_analysis_   clarify
   (plan→tools→finalize)  specialist        (ask vendor)
          │          (plan→tools→finalize→explain)
          └────────────────┼──────────────────┘
                           ▼
                    ┌──────────────┐
                    │   compose    │  Urdu reply + agent trace saved on the command
                    └──────────────┘

Save requests enter with ``phase="save"`` and go straight to the Inventory Specialist's
``save_reviewed_operation`` tool. The agents are not an authorization boundary: every
tool calls application services that check role and business scope themselves.
"""

from __future__ import annotations

import uuid
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.modules.agents.replies import compose_reply
from app.modules.agents.runtime import AgentRuntime, get_runtime, runtime_config
from app.modules.agents.specialists import (
    INVENTORY,
    SALES_ANALYSIS,
    SALES_ANALYSIS_INTENTS,
    build_specialist_graph,
)
from app.modules.agents.state import OrchestratorState
from app.modules.ai.schemas import ParsedCommand
from app.modules.commands.schemas import CommandResponse
from app.shared.enums import CommandIntent

if TYPE_CHECKING:
    from app.modules.business.service import BusinessContext
    from app.modules.commands.models import VoiceCommand
    from app.modules.commands.service import CommandOrchestrationService
    from app.modules.products.models import Product

_AGENT_HISTORY_LIMIT = 10
DEFAULT_CLARIFICATION = "Could you please clarify the product, quantity, or unit?"


async def interpret(state: OrchestratorState, config: RunnableConfig) -> dict[str, Any]:
    runtime = get_runtime(config)
    if state.get("parsed") is not None:
        runtime.parsed = ParsedCommand.model_validate(state["parsed"])
        return {}
    parsed = await runtime.workflow.interpret_command(
        command=runtime.command,
        context=runtime.context,
        language_hint=runtime.language_hint,
    )
    runtime.parsed = parsed
    runtime.record("interpret", intent=parsed.intent.value, language=parsed.language)
    return {"parsed": parsed.model_dump(mode="json")}


def classify_route(parsed: ParsedCommand, phase: str) -> tuple[str, str | None]:
    """Return (route, clarification question) for an interpreted command."""
    if phase == "save":
        # Every reviewed mutation (stock, sale record, product listing/update) belongs
        # to the Inventory Specialist.
        return INVENTORY, None
    if parsed.intent == CommandIntent.UNKNOWN or parsed.needs_clarification:
        return "clarify", parsed.clarification_question or DEFAULT_CLARIFICATION
    if parsed.intent in SALES_ANALYSIS_INTENTS:
        return SALES_ANALYSIS, None
    return INVENTORY, None


async def route(state: OrchestratorState, config: RunnableConfig) -> dict[str, Any]:
    runtime = get_runtime(config)
    assert runtime.parsed is not None
    target, question = classify_route(runtime.parsed, state.get("phase") or "preview")
    runtime.record("route", to=target, intent=runtime.parsed.intent.value)
    return {"route": target, "clarification": question}


async def clarify(state: OrchestratorState, config: RunnableConfig) -> dict[str, Any]:
    runtime = get_runtime(config)
    response = await runtime.workflow.request_clarification(
        runtime.command, state.get("clarification") or DEFAULT_CLARIFICATION
    )
    return {"response": response.model_dump(mode="json")}


async def compose(state: OrchestratorState, config: RunnableConfig) -> dict[str, Any]:
    """Compose the vendor reply in Urdu and persist the agent trace on the command."""
    runtime = get_runtime(config)
    response = state.get("response") or {}
    reply = compose_reply(response, state.get("explanation_ur"))
    command = runtime.command
    payload = dict(command.parsed_payload or {})
    run = {
        "phase": state.get("phase"),
        "route": state.get("route"),
        "planner": state.get("planner"),
        "tool": state.get("tool_name"),
        "reply_ur": reply,
        "explanation_ur": state.get("explanation_ur"),
        "steps": runtime.trace,
    }
    history = list(payload.get("agent_history") or [])
    history.append(run)
    payload["agent"] = run
    payload["agent_history"] = history[-_AGENT_HISTORY_LIMIT:]
    command.parsed_payload = payload
    session = runtime.workflow.session
    await session.commit()
    await session.refresh(command)
    return {
        "reply_ur": reply,
        "response": CommandResponse.model_validate(command).model_dump(mode="json"),
    }


def _route_edge(state: OrchestratorState) -> str:
    return state.get("route") or "clarify"


@lru_cache(maxsize=2)
def build_orchestrator_graph(phase: str) -> CompiledStateGraph:
    graph = StateGraph(OrchestratorState)
    graph.add_node("interpret", interpret)
    graph.add_node("route", route)
    graph.add_node("clarify", clarify)
    graph.add_node(INVENTORY, build_specialist_graph(INVENTORY, phase))
    graph.add_node(SALES_ANALYSIS, build_specialist_graph(SALES_ANALYSIS, phase))
    graph.add_node("compose", compose)
    graph.add_edge(START, "interpret")
    graph.add_edge("interpret", "route")
    graph.add_conditional_edges(
        "route",
        _route_edge,
        {INVENTORY: INVENTORY, SALES_ANALYSIS: SALES_ANALYSIS, "clarify": "clarify"},
    )
    for node in (INVENTORY, SALES_ANALYSIS, "clarify"):
        graph.add_edge(node, "compose")
    graph.add_edge("compose", END)
    return graph.compile(name=f"hissab_orchestrator_{phase}")


async def run_orchestrator(
    *,
    workflow: CommandOrchestrationService,
    command: VoiceCommand,
    context: BusinessContext,
    user_id: uuid.UUID,
    phase: str,
    parsed: ParsedCommand | None,
    language_hint: str | None = None,
    resolved_product: Product | None = None,
    idempotency_key: str | None = None,
) -> CommandResponse:
    if phase not in ("preview", "save"):
        raise ValueError(f"Unknown orchestrator phase '{phase}'.")
    runtime = AgentRuntime(
        workflow=workflow,
        context=context,
        user_id=user_id,
        command=command,
        phase=phase,
        parsed=parsed,
        language_hint=language_hint,
        resolved_product=resolved_product,
        idempotency_key=idempotency_key,
    )
    initial: OrchestratorState = {
        "phase": phase,  # type: ignore[typeddict-item]
        "parsed": parsed.model_dump(mode="json") if parsed is not None else None,
        "messages": [],
    }
    final = await build_orchestrator_graph(phase).ainvoke(initial, runtime_config(runtime))
    return CommandResponse.model_validate(final["response"])
