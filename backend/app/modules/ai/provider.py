"""Provider-independent LLM CommandParser interface and implementations."""

import json
import re
from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Any

import httpx
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.exceptions import ExternalProviderError
from app.modules.ai.prompts import build_interpretation_messages
from app.modules.ai.schemas import ParsedCommand
from app.shared.enums import CommandIntent, StockReasonCode

_URDU_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
_URDU_SCRIPT_RE = re.compile(r"[\u0600-\u06FF]")
_NUMBER_RE = re.compile(r"(?<![A-Za-z])(\d+(?:\.\d+)?)(?![A-Za-z])")

_WORD_NUMBERS: dict[str, Decimal] = {
    # English
    "zero": Decimal("0"),
    "one": Decimal("1"),
    "two": Decimal("2"),
    "three": Decimal("3"),
    "four": Decimal("4"),
    "five": Decimal("5"),
    "six": Decimal("6"),
    "seven": Decimal("7"),
    "eight": Decimal("8"),
    "nine": Decimal("9"),
    "ten": Decimal("10"),
    "twelve": Decimal("12"),
    "twenty": Decimal("20"),
    "fifty": Decimal("50"),
    "hundred": Decimal("100"),
    # Roman Urdu
    "aik": Decimal("1"),
    "ek": Decimal("1"),
    "do": Decimal("2"),
    "teen": Decimal("3"),
    "chaar": Decimal("4"),
    "char": Decimal("4"),
    "paanch": Decimal("5"),
    "panch": Decimal("5"),
    "chay": Decimal("6"),
    "saat": Decimal("7"),
    "aath": Decimal("8"),
    "nau": Decimal("9"),
    "das": Decimal("10"),
    "bees": Decimal("20"),
    "pachaas": Decimal("50"),
    "sau": Decimal("100"),
    # Urdu script
    "صفر": Decimal("0"),
    "ایک": Decimal("1"),
    "دو": Decimal("2"),
    "تین": Decimal("3"),
    "چار": Decimal("4"),
    "پانچ": Decimal("5"),
    "چھ": Decimal("6"),
    "سات": Decimal("7"),
    "آٹھ": Decimal("8"),
    "نو": Decimal("9"),
    "دس": Decimal("10"),
    "بیس": Decimal("20"),
    "پچاس": Decimal("50"),
    "سو": Decimal("100"),
}

UNIT_SYNONYMS: dict[str, str] = {
    "piece": "piece",
    "pieces": "piece",
    "pc": "piece",
    "pcs": "piece",
    "unit": "piece",
    "units": "piece",
    "عدد": "piece",
    "پیس": "piece",
    "packet": "packet",
    "packets": "packet",
    "pack": "packet",
    "packs": "packet",
    "pkt": "packet",
    "پیکٹ": "packet",
    "box": "box",
    "boxes": "box",
    "dabba": "box",
    "dabbay": "box",
    "ڈبہ": "box",
    "ڈبے": "box",
    "kg": "kg",
    "kgs": "kg",
    "kilo": "kg",
    "kilos": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "کلو": "kg",
    "کلوگرام": "kg",
    "gram": "gram",
    "grams": "gram",
    "g": "gram",
    "gm": "gram",
    "gms": "gram",
    "گرام": "gram",
    "litre": "litre",
    "litres": "litre",
    "liter": "litre",
    "liters": "litre",
    "l": "litre",
    "ltr": "litre",
    "لیٹر": "litre",
    "ml": "ml",
    "millilitre": "ml",
    "milliliter": "ml",
    "ملی لیٹر": "ml",
    "dozen": "dozen",
    "dozens": "dozen",
    "darjan": "dozen",
    "درجن": "dozen",
}

_STOPWORDS = frozenset(
    {
        "add",
        "remove",
        "deduct",
        "subtract",
        "reduce",
        "minus",
        "set",
        "update",
        "create",
        "new",
        "product",
        "item",
        "stock",
        "check",
        "how",
        "many",
        "much",
        "is",
        "are",
        "left",
        "available",
        "of",
        "to",
        "in",
        "the",
        "a",
        "an",
        "for",
        "please",
        "mein",
        "me",
        "ka",
        "ki",
        "ke",
        "ko",
        "se",
        "kar",
        "karo",
        "kardo",
        "do",
        "de",
        "dena",
        "shamil",
        "jama",
        "nikaal",
        "nikal",
        "nikalo",
        "kam",
        "ghata",
        "kitna",
        "kitne",
        "kitni",
        "hai",
        "hain",
        "baqi",
        "bacha",
        "naya",
        "nai",
        "record",
        "sale",
        "sales",
        "sell",
        "sold",
        "becha",
        "bechi",
        "bech",
        "bika",
        "bikay",
        "bikaya",
        "farokht",
        "k",
        "diye",
        "diya",
        "diyen",
        "hoe",
        "hoay",
        "hue",
        "بناؤ",
        "فروخت",
        "فروختی",
        "بیچا",
        "بیچے",
        "بیچیں",
        "ہوا",
        "ہوئے",
        "ہوئی",
        "میں",
        "کا",
        "کی",
        "کے",
        "کو",
        "سے",
        "شامل",
        "کر",
        "دو",
        "کرو",
        "نکال",
        "کم",
        "سیٹ",
        "اسٹاک",
        "کتنا",
        "کتنے",
        "ہے",
        "ہیں",
        "باقی",
        "نیا",
        "پروڈکٹ",
        "ڈال",
    }
)


class CommandParser(ABC):
    """Abstract cloud LLM CommandParser interface."""

    @abstractmethod
    async def interpret(
        self,
        transcript: str,
        context: dict[str, Any] | None = None,
    ) -> ParsedCommand:
        """Interpret a natural-language inventory command into structured data."""
        raise NotImplementedError


class MockCommandParser(CommandParser):
    """DEVELOPMENT/TEST ONLY deterministic multilingual rule-based command parser.

    Supports representative Urdu script, Roman Urdu, English, and mixed commands
    for local development and automated tests without external LLM API calls.
    """

    name = "mock_llm"

    async def interpret(
        self,
        transcript: str,
        context: dict[str, Any] | None = None,
    ) -> ParsedCommand:
        settings = get_settings()
        if settings.app_env == "production":
            raise ExternalProviderError(
                message="Mock LLM CommandParser is prohibited in production.",
                code="INVALID_PROVIDER_CONFIGURATION",
            )

        raw = transcript.strip()
        if not raw:
            return ParsedCommand(
                intent=CommandIntent.UNKNOWN,
                confidence=0.0,
                needs_clarification=True,
                clarification_question="Please say or type an inventory command.",
            )

        normalized = raw.translate(_URDU_DIGITS)
        lowered = normalized.casefold()
        language = self._detect_language(raw, context)

        # Normalize token stream for intent/unit/number extraction
        cleaned_text = re.sub(r"[۔،؟?!.,;:\"'()]+", " ", normalized)
        tokens = [t for t in cleaned_text.split() if t]
        lower_tokens = [t.casefold() for t in tokens]

        if any(
            phrase in lowered or phrase in raw
            for phrase in (
                "restock suggestion",
                "restock recommendations",
                "reorder suggestion",
                "stockout suggestion",
                "what should i restock",
                "kya restock",
                "کیا منگوانا",
                "تجویز",
            )
        ):
            return ParsedCommand(
                intent=CommandIntent.GET_RESTOCK_SUGGESTIONS,
                language=language,
                confidence=0.91,
            )

        if any(
            phrase in lowered or phrase in raw
            for phrase in (
                "wrong sale",
                "sale was wrong",
                "void sale",
                "cancel sale",
                "correct sale",
                "ghalat sale",
                "galat sale",
                "sale ghalat",
                "sale galat",
                "غلط فروخت",
                "فروخت غلط",
            )
        ):
            cleaned = re.sub(r"[۔،؟?!.,;:\"'()]+", " ", normalized)
            sale_tokens = [t for t in cleaned.split() if t]
            ignore = {
                "wrong", "void", "cancel", "correct", "ghalat", "galat", "غلط", "was",
                "sale", "فروخت", "the", "of", "ki", "ka", "thi", "tha", "تھی", "کی",
            }
            name_tokens = [t for t in sale_tokens if t.casefold() not in ignore]
            return ParsedCommand(
                intent=CommandIntent.CORRECT_SALE,
                product_name=self._extract_product_name(name_tokens),
                quantity=self._extract_quantity(cleaned, [t.casefold() for t in sale_tokens]),
                unit=self._extract_unit([t.casefold() for t in sale_tokens]),
                language=language,
                confidence=0.85,
            )

        has_report_request = any(
            phrase in lowered or phrase in raw
            for phrase in (
                "sales report",
                "weekly report",
                "monthly report",
                "daily report",
                "sales analysis",
                "bikri ki report",
                "sales ki report",
                "فروخت کی رپورٹ",
                "سیلز رپورٹ",
                "ہفتہ وار رپورٹ",
                "ماہانہ رپورٹ",
            )
        )
        if has_report_request:
            if "monthly" in lowered or "mahana" in lowered or "ماہانہ" in raw:
                report_period = "monthly"
            elif "daily" in lowered or "rozana" in lowered or "روزانہ" in raw:
                report_period = "daily"
            else:
                report_period = "weekly"
            week_start = None
            if "saturday" in lowered or "ہفتہ" in raw:
                week_start = "saturday"
            elif "monday" in lowered or "پیر" in raw:
                week_start = "monday"
            return ParsedCommand(
                intent=CommandIntent.GET_SALES_REPORT,
                report_period=report_period,
                week_start=week_start,
                language=language,
                confidence=0.91,
            )

        # Check multi-word low-stock & summary intents first
        if (
            "low stock" in lowered
            or "low-stock" in lowered
            or "kam stock" in lowered
            or "کم اسٹاک" in raw
            or "کونسی چیزیں کم" in raw
        ):
            return ParsedCommand(
                intent=CommandIntent.CHECK_LOW_STOCK,
                language=language,
                confidence=0.92,
                needs_clarification=False,
            )

        if "inventory summary" in lowered or "stock summary" in lowered or "خلاصہ" in raw:
            return ParsedCommand(
                intent=CommandIntent.GET_INVENTORY_SUMMARY,
                language=language,
                confidence=0.92,
                needs_clarification=False,
            )

        if (
            "list products" in lowered
            or "show products" in lowered
            or "all products" in lowered
            or "سب مصنوعات" in raw
            or "ساری چیزیں" in raw
        ):
            return ParsedCommand(
                intent=CommandIntent.LIST_PRODUCTS,
                language=language,
                confidence=0.90,
                needs_clarification=False,
            )

        # Detect intent signals (check for conflicting actions too)
        has_add_stock = bool(
            set(lower_tokens) & {"add", "restock", "plus", "shamil", "jama", "شامل", "جمع", "ڈال"}
        ) or bool(re.search(r"\bdaal\s+(?:do|de|dein|dena)\b", lowered))
        has_record_sale = bool(
            set(lower_tokens)
            & {
                "sale",
                "sales",
                "sell",
                "sold",
                "becha",
                "bechi",
                "bech",
                "bika",
                "bikay",
                "bikaya",
                "farokht",
                "فروخت",
                "فروختی",
                "بیچا",
                "بیچے",
                "بیچیں",
            }
        )
        has_remove_stock = bool(
            set(lower_tokens)
            & {
                "remove",
                "deduct",
                "subtract",
                "reduce",
                "minus",
                "nikaal",
                "nikal",
                "nikalo",
                "ghata",
                "نکال",
                "نکالو",
                "کم",
            }
        )
        has_set_stock = bool(set(lower_tokens) & {"set", "سیٹ"}) or "kar do to" in lowered
        has_add_product = (
            ("add product" in lowered)
            or ("create product" in lowered)
            or ("new product" in lowered)
            or ("naya product" in lowered)
            or ("نیا پروڈکٹ" in raw)
        )
        has_check_stock = bool(
            set(lower_tokens)
            & {"check", "left", "remaining", "available", "kitna", "kitne", "kitni", "کتنا", "کتنے"}
        ) or ("how many" in lowered or "how much" in lowered)

        # Conflicting action signals
        if has_add_stock and has_remove_stock:
            return ParsedCommand(
                intent=CommandIntent.UNKNOWN,
                language=language,
                confidence=0.35,
                needs_clarification=True,
                clarification_question=(
                    "Your command mentions both adding and removing stock. "
                    "Please clarify which operation you want."
                ),
            )

        if has_add_product:
            intent = CommandIntent.ADD_PRODUCT
        elif has_set_stock:
            intent = CommandIntent.SET_STOCK
        elif has_record_sale:
            intent = CommandIntent.RECORD_SALE
        elif has_remove_stock:
            intent = CommandIntent.REMOVE_STOCK
        elif has_add_stock:
            intent = CommandIntent.ADD_STOCK
        elif has_check_stock:
            intent = CommandIntent.CHECK_STOCK
        else:
            intent = CommandIntent.UNKNOWN

        quantity = self._extract_quantity(normalized, lower_tokens)
        unit = self._extract_unit(lower_tokens)
        product_name = self._extract_product_name(tokens)

        if intent == CommandIntent.UNKNOWN:
            return ParsedCommand(
                intent=CommandIntent.UNKNOWN,
                product_name=product_name,
                quantity=quantity,
                unit=unit,
                language=language,
                confidence=0.25,
                needs_clarification=True,
                clarification_question=(
                    "I could not understand the inventory action. "
                    "Please specify whether to add, remove, set, or check stock."
                ),
            )

        needs_clarification = False
        clarification_question: str | None = None
        if intent in (
            CommandIntent.ADD_STOCK,
            CommandIntent.REMOVE_STOCK,
            CommandIntent.SET_STOCK,
            CommandIntent.RECORD_SALE,
        ):
            if quantity is None:
                needs_clarification = True
                clarification_question = "Please specify the quantity for this stock operation."
            elif not product_name:
                needs_clarification = True
                clarification_question = "Please specify which product you want to update."
        elif intent == CommandIntent.CHECK_STOCK and not product_name:
            needs_clarification = True
            clarification_question = "Which product's stock would you like to check?"

        return ParsedCommand(
            intent=intent,
            product_name=product_name,
            quantity=quantity,
            unit=unit,
            reason_code=self._extract_reason_code(raw, intent),
            language=language,
            confidence=0.91 if not needs_clarification else 0.55,
            needs_clarification=needs_clarification,
            clarification_question=clarification_question,
        )

    @staticmethod
    def _detect_language(text: str, context: dict[str, Any] | None) -> str:
        has_urdu = bool(_URDU_SCRIPT_RE.search(text))
        has_latin = bool(re.search(r"[A-Za-z]", text))
        if has_urdu and has_latin:
            return "mixed"
        if has_urdu:
            return "ur"
        lowered_tokens = {t.strip(".,?!").casefold() for t in text.split()}
        if lowered_tokens & {"cheeni", "mein", "kar", "kardo", "nikaal", "kitna", "hai", "daal"}:
            return "ur-Latn"
        if context and context.get("language_hint"):
            return str(context["language_hint"])
        return "en"

    @staticmethod
    def _extract_quantity(normalized_text: str, lower_tokens: list[str]) -> Decimal | None:
        num_match = _NUMBER_RE.search(normalized_text)
        if num_match:
            return Decimal(num_match.group(1))
        for tok in lower_tokens:
            if tok in _WORD_NUMBERS:
                return _WORD_NUMBERS[tok]
        return None

    @staticmethod
    def _extract_unit(lower_tokens: list[str]) -> str | None:
        for tok in lower_tokens:
            if tok in UNIT_SYNONYMS:
                return UNIT_SYNONYMS[tok]
        return None

    @staticmethod
    def _extract_product_name(tokens: list[str]) -> str | None:
        kept: list[str] = []
        for tok in tokens:
            low = tok.casefold()
            if low in _STOPWORDS:
                continue
            if low in UNIT_SYNONYMS:
                continue
            if _NUMBER_RE.fullmatch(tok) or low in _WORD_NUMBERS:
                continue
            # Avoid picking up "do" when used as Roman Urdu auxiliary ("kar do")
            kept.append(tok)
        if not kept:
            return None
        return " ".join(kept)

    @staticmethod
    def _extract_reason_code(
        transcript: str,
        intent: CommandIntent,
    ) -> StockReasonCode | None:
        if intent == CommandIntent.RECORD_SALE:
            return StockReasonCode.SALE
        lowered = transcript.casefold()
        if any(term in lowered for term in ("expired", "expiry", "میعاد ختم")):
            return StockReasonCode.EXPIRED
        if any(
            term in lowered
            for term in ("spoiled", "rotten", "kharab", "خراب", "سڑ", "گل سڑ")
        ):
            return StockReasonCode.SPOILED
        if any(
            term in lowered
            for term in ("mistake", "by mistake", "galti", "ghalti", "غلطی", "بھول")
        ):
            return StockReasonCode.ENTRY_MISTAKE
        if any(term in lowered for term in ("household", "ghar", "گھر", "home use")):
            return StockReasonCode.HOUSEHOLD_USE
        if "other reason" in lowered or "koi aur wajah" in lowered:
            return StockReasonCode.OTHER
        if intent == CommandIntent.ADD_STOCK:
            return StockReasonCode.RESTOCK
        return None


class CloudHttpCommandParser(CommandParser):
    """Configurable OpenAI-compatible HTTP LLM CommandParser."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str = "gpt-4o-mini",
        timeout_seconds: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
        extra_headers: dict[str, str] | None = None,
        provider_name: str = "cloud_http",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self._http_client = http_client
        self.extra_headers = extra_headers or {}
        self.name = f"{provider_name}_llm"

    async def interpret(
        self,
        transcript: str,
        context: dict[str, Any] | None = None,
    ) -> ParsedCommand:
        if not self.base_url or not self.api_key:
            raise ExternalProviderError(
                message="Cloud LLM provider credentials or base URL are not configured.",
                code="LLM_NOT_CONFIGURED",
                status_code=503,
            )

        endpoint = f"{self.base_url}/chat/completions"
        headers = {
            **self.extra_headers,
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": self.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": build_interpretation_messages(transcript, context),
        }

        try:
            if self._http_client is not None:
                response = await self._http_client.post(
                    endpoint,
                    headers=headers,
                    json=body,
                    timeout=self.timeout_seconds,
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    response = await client.post(endpoint, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise ExternalProviderError(
                message="AI command interpretation timed out.",
                code="LLM_TIMEOUT",
                status_code=504,
            ) from exc
        except httpx.HTTPError as exc:
            raise ExternalProviderError(
                message="Failed to reach AI command interpretation provider.",
                code="LLM_CONNECTION_ERROR",
                status_code=502,
            ) from exc

        if response.status_code >= 400:
            raise ExternalProviderError(
                message="AI command interpretation provider returned an error.",
                code="LLM_PROVIDER_ERROR",
                status_code=502,
                details={"provider_status": response.status_code},
            )

        try:
            payload = response.json()
            raw_content = payload["choices"][0]["message"]["content"]
            parsed_json = json.loads(raw_content)
            return ParsedCommand.model_validate(parsed_json)
        except (KeyError, IndexError, TypeError, ValueError, ValidationError) as exc:
            raise ExternalProviderError(
                message="AI provider returned invalid structured command output.",
                code="LLM_INVALID_OUTPUT",
                status_code=502,
            ) from exc


class FallbackCommandParser(CommandParser):
    """Try each provider in order; move on only when a provider fails (not on bad input)."""

    def __init__(self, parsers: list[CommandParser]) -> None:
        if not parsers:
            raise ValueError("At least one command parser is required.")
        self.parsers = parsers
        self.name = getattr(parsers[0], "name", "llm")
        self.last_provider_name = self.name

    async def interpret(
        self,
        transcript: str,
        context: dict[str, Any] | None = None,
    ) -> ParsedCommand:
        last_error: ExternalProviderError | None = None
        for parser in self.parsers:
            try:
                parsed = await parser.interpret(transcript, context=context)
            except ExternalProviderError as exc:
                last_error = exc
                continue
            self.last_provider_name = getattr(parser, "name", "llm")
            return parsed
        assert last_error is not None
        raise last_error


def build_command_parser(settings: Settings | None = None) -> CommandParser:
    """Instantiate the configured CommandParser (with optional fallback provider)."""
    from app.core.ai_providers import resolve_endpoints

    cfg = settings or get_settings()
    if cfg.llm_provider == "mock":
        if cfg.app_env == "production":
            raise ExternalProviderError(
                message="Mock LLM CommandParser cannot be used in production.",
                code="INVALID_PROVIDER_CONFIGURATION",
            )
        return MockCommandParser()
    parsers: list[CommandParser] = [
        CloudHttpCommandParser(
            base_url=endpoint.base_url,
            api_key=endpoint.api_key,
            model=endpoint.model,
            timeout_seconds=cfg.llm_timeout_seconds,
            extra_headers=endpoint.headers,
            provider_name=endpoint.name,
        )
        for endpoint in resolve_endpoints("llm", cfg)
    ]
    return parsers[0] if len(parsers) == 1 else FallbackCommandParser(parsers)
