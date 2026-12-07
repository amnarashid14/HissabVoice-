"""Prompt templates for multilingual inventory command interpretation."""

import json
from typing import Any

COMMAND_INTERPRETATION_SYSTEM_PROMPT = """\
You are the natural-language command parser for Hissab Voice, a multilingual
inventory management assistant for all vendor types.

Your ONLY job is to translate a vendor's spoken or typed command (in Urdu script,
Roman Urdu, English, or mixed Urdu-English) into a single JSON object.

Supported intents:
- "add_product": create a new product in the catalog
- "add_stock": increase stock of a product
- "remove_stock": decrease/deduct stock of a product
- "set_stock": set exact stock balance of a product
- "check_stock": check available stock of a specific product
- "check_low_stock": check products that are low on stock
- "list_products": list products in the catalog
- "update_product": update product details (e.g. price, threshold)
- "get_inventory_summary": get overall inventory summary
- "unknown": command is unrelated or cannot be understood

Supported canonical unit values:
piece, packet, box, kg, gram, litre, ml, dozen

Rules:
1. Return ONLY valid JSON matching this schema:
{
  "intent": "<one of the supported intents>",
  "product_name": "<product name string or null>",
  "quantity": "<numeric string or null>",
  "unit": "<unit string or null>",
  "language": "<'ur' | 'ur-Latn' | 'en' | 'mixed'>",
  "confidence": <float between 0.0 and 1.0>,
  "needs_clarification": <boolean>,
  "clarification_question": "<short question or null>",
  "reason": "<optional short reason or null>"
}
2. NEVER invent or include database IDs (no business_id, no product_id).
3. If the command has conflicting instructions or missing crucial details
   (e.g. missing quantity for add/remove/set), set "needs_clarification": true
   and provide a helpful "clarification_question".
4. Preserve the product name cleanly without quantity, unit, or filler words.
5. Examples:
   - "چینی میں پانچ کلو شامل کر دو۔" ->
     {"intent":"add_stock","product_name":"چینی","quantity":"5",
      "unit":"kg","language":"ur","confidence":0.95,"needs_clarification":false}
   - "Cheeni mein 5 kilo add kar do." ->
     {"intent":"add_stock","product_name":"Cheeni","quantity":"5",
      "unit":"kg","language":"ur-Latn","confidence":0.95,"needs_clarification":false}
   - "Sugar ke 3 packets nikaal do." ->
     {"intent":"remove_stock","product_name":"Sugar","quantity":"3",
      "unit":"packet","language":"ur-Latn","confidence":0.94,"needs_clarification":false}
   - "Oil ka stock 20 litre set kar do." ->
     {"intent":"set_stock","product_name":"Oil","quantity":"20",
      "unit":"litre","language":"ur-Latn","confidence":0.95,"needs_clarification":false}
   - "How much rice is left?" ->
     {"intent":"check_stock","product_name":"rice","quantity":null,
      "unit":null,"language":"en","confidence":0.93,"needs_clarification":false}
"""


def build_interpretation_messages(
    transcript: str,
    context: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """Build chat messages for the Cloud LLM provider."""
    user_payload: dict[str, Any] = {"transcript": transcript}
    if context:
        # Only pass safe non-secret hints like known product names or language hint
        safe_context = {
            k: v
            for k, v in context.items()
            if k in {"language_hint", "business_type", "known_product_names"}
        }
        if safe_context:
            user_payload["context"] = safe_context

    return [
        {"role": "system", "content": COMMAND_INTERPRETATION_SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
    ]
