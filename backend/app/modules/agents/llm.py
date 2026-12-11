"""LLM adapters used by the agents: optional tool-calling planner and Urdu narrator.

Both are optional. With ``LLM_PROVIDER=mock`` (dev/test) the specialists plan tool calls
deterministically and explanations use fixed Urdu templates, so tests need no API key.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def build_chat_model(settings: Settings | None = None) -> BaseChatModel | None:
    """Return the configured chat model (Groq / OpenRouter / OpenAI-compatible), or None.

    When a fallback provider is configured, the returned runnable tries it on failure.
    """
    from app.core.ai_providers import resolve_endpoints

    settings = settings or get_settings()
    endpoints = [e for e in resolve_endpoints("llm", settings) if e.configured]
    if not endpoints:
        return None
    from langchain_openai import ChatOpenAI

    models = [
        ChatOpenAI(
            model=endpoint.model,
            base_url=endpoint.base_url,
            api_key=endpoint.api_key,
            default_headers=endpoint.headers or None,
            timeout=settings.llm_timeout_seconds,
            temperature=0,
            max_retries=1,
        )
        for endpoint in endpoints
    ]
    return models[0] if len(models) == 1 else _ChatWithFallback(models)


class _ChatWithFallback:
    """Minimal async chat wrapper: try each model; supports bind_tools and ainvoke."""

    def __init__(self, models: list[Any]) -> None:
        self.models = models

    def bind_tools(self, tools: Any, **kwargs: Any) -> _ChatWithFallback:
        return _ChatWithFallback([m.bind_tools(tools, **kwargs) for m in self.models])

    async def ainvoke(self, messages: Any, **kwargs: Any) -> Any:
        last_error: Exception | None = None
        for model in self.models:
            try:
                return await model.ainvoke(messages, **kwargs)
            except Exception as exc:  # noqa: BLE001 - move on to the fallback provider
                last_error = exc
        assert last_error is not None
        raise last_error


# --------------------------------------------------------------------------- narrator

NARRATOR_SYSTEM_PROMPT = """\
You explain shop sales figures to a Pakistani vendor in short, simple Urdu (Urdu script).
Use ONLY the numbers in the JSON you are given. Do not calculate, round, estimate, or add
any number that is not in the JSON. Never mention cost or profit if the JSON has none.
Keep it to at most four sentences. Product names may stay as given.
"""

_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")
_URDU_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _numbers_in(text: str) -> set[Decimal]:
    found: set[Decimal] = set()
    for raw in _NUMBER_RE.findall(text.translate(_URDU_DIGITS)):
        try:
            found.add(Decimal(raw.replace(",", "")).normalize())
        except InvalidOperation:
            continue
    return found


def explanation_is_grounded(explanation: str, figures: dict[str, Any]) -> bool:
    """True when every number in the explanation also appears in the source figures."""
    allowed = _numbers_in(json.dumps(figures, ensure_ascii=False, default=str))
    return _numbers_in(explanation) <= allowed


def sales_report_figures(result: dict[str, Any]) -> dict[str, Any]:
    """Pick the figures a narrator may mention from a role-filtered sales report."""
    products = sorted(
        result.get("products") or [],
        key=lambda p: Decimal(str(p.get("units_sold") or "0")),
        reverse=True,
    )
    figures: dict[str, Any] = {
        "period": result.get("period_type"),
        "period_start": result.get("period_start"),
        "period_end": result.get("period_end"),
        "currency": result.get("currency"),
        "total_revenue": result.get("total_revenue"),
        "units_sold_by_unit": result.get("units_sold_by_unit"),
        "top_products": [
            {
                "name_ur": p.get("name_ur"),
                "units_sold": p.get("units_sold"),
                "revenue": p.get("revenue"),
                "previous_units_sold": p.get("previous_units_sold"),
                "performance": p.get("performance_label"),
            }
            for p in products[:3]
        ],
    }
    return figures


def restock_figures(result: dict[str, Any]) -> dict[str, Any]:
    return {
        "count": result.get("count"),
        "items": [
            {
                "name_ur": item.get("product_name_ur"),
                "current_stock": item.get("current_stock"),
                "suggested_quantity": item.get("suggested_quantity"),
                "unit": item.get("unit_code"),
                "confidence": item.get("confidence"),
            }
            for item in (result.get("items") or [])[:5]
        ],
    }


def template_explanation(kind: str, figures: dict[str, Any]) -> str:
    """Deterministic Urdu explanation used in mock mode or when the LLM is unavailable."""
    if kind == "sales_report":
        period = {"daily": "آج", "weekly": "اس ہفتے", "monthly": "اس مہینے"}.get(
            str(figures.get("period")), "اس مدت"
        )
        text = f"{period} کی کل فروخت {figures.get('total_revenue')} {figures.get('currency')} رہی۔"
        top = figures.get("top_products") or []
        if top and Decimal(str(top[0].get("units_sold") or "0")) > 0:
            text += (
                f" سب سے زیادہ فروخت {top[0].get('name_ur')} کی ہوئی"
                f" ({top[0].get('units_sold')})۔"
            )
        else:
            text += " اس مدت میں کوئی فروخت درج نہیں ہوئی۔"
        return text
    if kind == "restock":
        items = figures.get("items") or []
        if not items:
            return "ابھی کسی پروڈکٹ کو دوبارہ اسٹاک کرنے کی ضرورت نہیں۔"
        first = items[0]
        return (
            f"{figures.get('count')} پروڈکٹس کو دوبارہ اسٹاک کرنے کی تجویز ہے۔ "
            f"مثلاً {first.get('name_ur')}: موجودہ اسٹاک {first.get('current_stock')}، "
            f"تجویز کردہ مقدار {first.get('suggested_quantity')}۔ "
            "یہ صرف تجویز ہے، Save کے بغیر اسٹاک نہیں بدلے گا۔"
        )
    return ""


async def explain_in_urdu(
    kind: str,
    figures: dict[str, Any],
    model: BaseChatModel | None,
) -> tuple[str, str]:
    """Return (explanation, source) where source is 'llm' or 'template'.

    LLM output is accepted only if it introduces no number absent from ``figures``.
    """
    if model is not None:
        try:
            reply = await model.ainvoke(
                [
                    SystemMessage(content=NARRATOR_SYSTEM_PROMPT),
                    HumanMessage(content=json.dumps(figures, ensure_ascii=False, default=str)),
                ]
            )
            text = str(reply.content).strip()
            if text and explanation_is_grounded(text, figures):
                return text, "llm"
            logger.warning("Discarded ungrounded LLM explanation; using template")
        except Exception:  # noqa: BLE001 - provider failures must not break the report
            logger.warning("LLM explanation failed; using template", exc_info=True)
    return template_explanation(kind, figures), "template"
