"""Per-request runtime handed to graph nodes and tools through ``RunnableConfig``.

The runtime is never serialized into graph state or shown to an LLM. Tools read the
business context and services from it, so a model cannot choose which business, user,
or product ID an operation applies to.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from langchain_core.runnables import RunnableConfig

if TYPE_CHECKING:
    from app.modules.ai.schemas import ParsedCommand
    from app.modules.business.service import BusinessContext
    from app.modules.commands.models import VoiceCommand
    from app.modules.commands.service import CommandOrchestrationService
    from app.modules.products.models import Product

RUNTIME_KEY = "hissab_runtime"


@dataclass
class AgentRuntime:
    """Trusted, request-scoped dependencies for the orchestrator and specialists."""

    workflow: CommandOrchestrationService
    context: BusinessContext
    user_id: uuid.UUID
    command: VoiceCommand
    phase: str
    parsed: ParsedCommand | None = None
    language_hint: str | None = None
    resolved_product: Product | None = None
    idempotency_key: str | None = None
    trace: list[dict[str, Any]] = field(default_factory=list)

    def record(self, step: str, **details: Any) -> None:
        """Append a JSON-safe step to the agent trace stored on the command."""
        self.trace.append({"step": step, **details})


def get_runtime(config: RunnableConfig | None) -> AgentRuntime:
    configurable = (config or {}).get("configurable") or {}
    runtime = configurable.get(RUNTIME_KEY)
    if not isinstance(runtime, AgentRuntime):
        raise RuntimeError("Agent runtime is missing from the graph config.")
    return runtime


def runtime_config(runtime: AgentRuntime) -> RunnableConfig:
    return {"configurable": {RUNTIME_KEY: runtime}}
