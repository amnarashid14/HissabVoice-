"""Shared helpers for specialist tools."""

from __future__ import annotations

from typing import Any

from langchain_core.runnables import RunnableConfig

from app.modules.agents.runtime import AgentRuntime, get_runtime
from app.modules.ai.schemas import ParsedCommand
from app.modules.commands.schemas import CommandResponse
from app.shared.enums import CommandIntent


def task_command(
    runtime: AgentRuntime,
    intent: CommandIntent,
    updates: dict[str, Any],
) -> ParsedCommand:
    """Merge tool arguments into the orchestrator's interpretation and re-validate them.

    Arguments are validated through ``ParsedCommand`` again, so a tool call cannot carry
    fields (such as IDs) that the interpretation schema does not allow.
    """
    base = runtime.parsed.model_dump(mode="json") if runtime.parsed else {}
    base.update({k: v for k, v in updates.items() if v is not None})
    base["intent"] = intent.value
    base["needs_clarification"] = False
    return ParsedCommand.model_validate(base)


def tool_output(
    runtime: AgentRuntime,
    tool_name: str,
    args: dict[str, Any],
    response: CommandResponse,
) -> tuple[str, dict[str, Any]]:
    """Return (content for the agent transcript, structured artifact for the graph)."""
    runtime.record(
        "tool",
        tool=tool_name,
        args={k: str(v) for k, v in args.items() if v is not None},
        status=response.status.value,
    )
    data = response.model_dump(mode="json")
    summary = f"{tool_name} -> command status '{data['status']}'"
    if data.get("clarification_message"):
        summary += f": {data['clarification_message']}"
    return summary, data


def runtime_from(config: RunnableConfig) -> AgentRuntime:
    return get_runtime(config)
