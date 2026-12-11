"""Urdu-script vendor replies composed by the orchestrator from the command outcome."""

from __future__ import annotations

from typing import Any

from app.modules.commands.urdu_messages import urdu_line

_STATUS_REPLIES = {
    "awaiting_review": (
        "براہِ کرم تفصیل چیک کریں، ضرورت ہو تو ترمیم کریں، پھر محفوظ کریں (Save) دبائیں۔"
    ),
    "awaiting_confirmation": (
        "یہ پروڈکٹ آپ کی فہرست میں نہیں ہے۔ کیا آپ اسے نئی پروڈکٹ کے طور پر شامل کرنا چاہتے ہیں؟"
    ),
    "needs_clarification": "مزید وضاحت درکار ہے۔",
    "cancelled": "کارروائی منسوخ کر دی گئی۔",
    "failed": "کارروائی مکمل نہیں ہو سکی۔ کوئی تبدیلی محفوظ نہیں ہوئی۔",
}

_EXECUTED_ACTIONS = {
    "sale_recorded": "فروخت محفوظ ہو گئی۔",
    "product_created": "نئی پروڈکٹ فہرست میں شامل ہو گئی۔",
    "product_updated": "پروڈکٹ کی تفصیل اپ ڈیٹ ہو گئی۔",
}


_UNITS_UR = {
    "piece": "عدد",
    "packet": "پیکٹ",
    "box": "ڈبہ",
    "kg": "کلو",
    "gram": "گرام",
    "litre": "لیٹر",
    "ml": "ملی لیٹر",
    "dozen": "درجن",
}


def _number(value: object) -> str:
    """15.000 -> 15, 2.500 -> 2.5 (spoken and shown without trailing zeros)."""
    text = str(value)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def compose_reply(response: dict[str, Any], explanation_ur: str | None = None) -> str:
    status = str(response.get("status"))
    if status == "needs_clarification":
        return urdu_line(response.get("clarification_message")) or _STATUS_REPLIES[status]
    if status != "executed":
        return _STATUS_REPLIES.get(status, "")

    if explanation_ur:
        return explanation_ur
    result = (response.get("parsed_payload") or {}).get("execution_result") or {}
    action = result.get("action")
    if action in _EXECUTED_ACTIONS:
        return _EXECUTED_ACTIONS[action]
    if "current_stock" in result and "product_name" in result:
        name = result.get("product_name_ur") or result["product_name"]
        return (
            f"{name} کا موجودہ اسٹاک {_number(result['current_stock'])} "
            f"{_UNITS_UR.get(str(result.get('unit_code', '')), result.get('unit_code', ''))} ہے۔"
        ).replace("  ", " ")
    if "new_stock" in result:
        return f"اسٹاک محفوظ ہو گیا۔ نیا بیلنس: {_number(result['new_stock'])}۔"
    if "low_stock_count" in result:
        return f"{result['low_stock_count']} پروڈکٹس کا اسٹاک کم ہے۔"
    return "کام مکمل ہو گیا۔"
