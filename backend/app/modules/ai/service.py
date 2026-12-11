"""CommandParserService wrapping AI interpretation and deterministic field extraction."""

from decimal import Decimal
from typing import Any

from app.core.config import Settings, get_settings
from app.modules.ai.provider import (
    UNIT_SYNONYMS,
    CommandParser,
    build_command_parser,
)
from app.modules.ai.schemas import CommandInterpretationResult, ParsedCommand
from app.shared.enums import CommandIntent, UnitCode


class CommandParserService:
    """Service layer isolating AI command interpretation and validation helpers."""

    def __init__(
        self,
        parser: CommandParser | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.parser = parser or build_command_parser(self.settings)

    async def interpret_transcript(
        self,
        transcript: str,
        context: dict[str, Any] | None = None,
    ) -> CommandInterpretationResult:
        parsed = await self.parser.interpret(transcript, context=context)
        if parsed.unit:
            canonical = self.normalize_unit(parsed.unit)
            if canonical is not None:
                parsed.unit = canonical

        provider_name = str(
            getattr(self.parser, "last_provider_name", None)
            or getattr(self.parser, "name", "llm")
        )
        return CommandInterpretationResult(
            parsed=parsed,
            provider_name=provider_name,
            is_mock=(provider_name == "mock_llm"),
        )

    @staticmethod
    def validate_intent(parsed: ParsedCommand) -> CommandIntent:
        return parsed.intent

    @staticmethod
    def extract_product(parsed: ParsedCommand) -> str | None:
        return parsed.product_name

    @staticmethod
    def extract_quantity(parsed: ParsedCommand) -> Decimal | None:
        return parsed.quantity

    @staticmethod
    def extract_unit(parsed: ParsedCommand) -> UnitCode | None:
        if not parsed.unit:
            return None
        canonical = CommandParserService.normalize_unit(parsed.unit)
        if canonical is None:
            return None
        try:
            return UnitCode(canonical)
        except ValueError:
            return None

    @staticmethod
    def normalize_unit(raw_unit: str) -> str | None:
        key = raw_unit.strip().casefold()
        if key in UNIT_SYNONYMS:
            return UNIT_SYNONYMS[key]
        try:
            return UnitCode(key).value
        except ValueError:
            return None
