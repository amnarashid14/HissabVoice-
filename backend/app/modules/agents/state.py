"""Graph state shared by the orchestrator and specialist subgraphs.

State holds only JSON-safe values: the interpreted command, the routing decision, the
tool-call messages, and the outcome. Trusted objects live in ``AgentRuntime``.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

Route = Literal["inventory", "sales_analysis", "clarify"]


class OrchestratorState(TypedDict, total=False):
    phase: Literal["preview", "save"]
    parsed: dict[str, Any] | None
    route: Route | None
    clarification: str | None
    messages: Annotated[list[AnyMessage], add_messages]
    planner: Literal["deterministic", "llm"] | None
    tool_name: str | None
    tool_result: dict[str, Any] | None
    explanation_ur: str | None
    reply_ur: str | None
    response: dict[str, Any] | None
