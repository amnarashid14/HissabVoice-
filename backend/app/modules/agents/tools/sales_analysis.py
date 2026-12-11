"""Sales Analysis Specialist tools: deterministic reports and restock suggestions.

These tools only read. Numbers come from the analytics services; an LLM may later explain
them in Urdu but never computes or alters them.
"""

from __future__ import annotations

from typing import Any, Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from app.modules.agents.tools._common import runtime_from, task_command, tool_output
from app.shared.enums import CommandIntent


class SalesReportArgs(BaseModel):
    period: Literal["daily", "weekly", "monthly"] = Field(default="weekly")
    week_start: Literal["monday", "saturday"] | None = Field(default=None)


class NoArgs(BaseModel):
    pass


async def _analysis(
    config: RunnableConfig,
    tool_name: str,
    intent: CommandIntent,
    args: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    runtime = runtime_from(config)
    parsed = task_command(runtime, intent, args)
    response = await runtime.workflow.execute_command(
        command=runtime.command,
        parsed=parsed,
        product=None,
        context=runtime.context,
        user_id=runtime.user_id,
    )
    return tool_output(runtime, tool_name, args, response)


@tool(args_schema=SalesReportArgs, response_format="content_and_artifact")
async def get_sales_report(
    config: RunnableConfig,
    period: str = "weekly",
    week_start: str | None = None,
) -> tuple[str, Any]:
    """Get the deterministic sales report for the current day, week, or month.

    Role-filtered: cost and inventory-return figures are hidden from staff.
    """
    args = {"report_period": period}
    if week_start is not None:
        args["week_start"] = week_start
    return await _analysis(config, "get_sales_report", CommandIntent.GET_SALES_REPORT, args)


@tool(args_schema=NoArgs, response_format="content_and_artifact")
async def get_restock_suggestions(config: RunnableConfig) -> tuple[str, Any]:
    """Get restock suggestions from 28-day sales and low-stock thresholds (no stock change)."""
    return await _analysis(
        config, "get_restock_suggestions", CommandIntent.GET_RESTOCK_SUGGESTIONS, {}
    )


SALES_ANALYSIS_TOOLS = [get_sales_report, get_restock_suggestions]
