"""CommandOrchestrationService managing the full voice/text command lifecycle."""

import re
import uuid
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    InsufficientStockError,
    NotFoundError,
)
from app.modules.ai.schemas import ParsedCommand
from app.modules.ai.service import CommandParserService
from app.modules.business.service import BusinessContext, BusinessService
from app.modules.commands.models import VoiceCommand
from app.modules.commands.repository import CommandRepository
from app.modules.commands.schemas import CommandResponse
from app.modules.commands.urdu_messages import (
    localize_clarification,
    missing_details_question,
)
from app.modules.inventory.schemas import StockAdjustmentRequest
from app.modules.inventory.service import InventoryService
from app.modules.products.models import Product
from app.modules.products.schemas import ProductCreateRequest, ProductUpdateRequest
from app.modules.products.service import ProductMatchResult, ProductService
from app.modules.sales.schemas import SaleCreateRequest
from app.modules.sales.service import SaleService
from app.modules.voice.provider import AudioInput
from app.modules.voice.service import SpeechToTextService
from app.shared.enums import (
    BusinessRole,
    CommandIntent,
    CommandStatus,
    StockReasonCode,
    UnitCode,
)
from app.shared.schemas import PaginatedResponse
from app.shared.utilities import normalize_name

_ALLOWED_TRANSITIONS: dict[CommandStatus, frozenset[CommandStatus]] = {
    CommandStatus.RECEIVED: frozenset(
        {
            CommandStatus.TRANSCRIBED,
            CommandStatus.PARSED,
            CommandStatus.FAILED,
            CommandStatus.CANCELLED,
        }
    ),
    CommandStatus.TRANSCRIBED: frozenset(
        {
            CommandStatus.PARSED,
            CommandStatus.FAILED,
            CommandStatus.CANCELLED,
        }
    ),
    CommandStatus.PARSED: frozenset(
        {
            CommandStatus.NEEDS_CLARIFICATION,
            CommandStatus.AWAITING_CONFIRMATION,
            CommandStatus.AWAITING_REVIEW,
            CommandStatus.EXECUTED,
            CommandStatus.FAILED,
            CommandStatus.CANCELLED,
        }
    ),
    CommandStatus.NEEDS_CLARIFICATION: frozenset(
        {
            CommandStatus.PARSED,
            CommandStatus.NEEDS_CLARIFICATION,
            CommandStatus.AWAITING_CONFIRMATION,
            CommandStatus.AWAITING_REVIEW,
            CommandStatus.EXECUTED,
            CommandStatus.FAILED,
            CommandStatus.CANCELLED,
        }
    ),
    CommandStatus.AWAITING_CONFIRMATION: frozenset(
        {
            CommandStatus.AWAITING_REVIEW,
            CommandStatus.EXECUTED,
            CommandStatus.CANCELLED,
            CommandStatus.FAILED,
            CommandStatus.NEEDS_CLARIFICATION,
        }
    ),
    CommandStatus.AWAITING_REVIEW: frozenset(
        {
            # Save commits a reviewed command directly.
            CommandStatus.EXECUTED,
            CommandStatus.PARSED,
            CommandStatus.NEEDS_CLARIFICATION,
            CommandStatus.CANCELLED,
            CommandStatus.FAILED,
        }
    ),
    CommandStatus.EXECUTED: frozenset(),
    CommandStatus.FAILED: frozenset(),
    CommandStatus.CANCELLED: frozenset(),
}


class CommandOrchestrationService:
    """Coordinates STT, LLM parsing, product resolution, confirmation, and safe execution."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        stt_service: SpeechToTextService | None = None,
        parser_service: CommandParserService | None = None,
    ) -> None:
        self.session = session
        self.repo = CommandRepository(session)
        self.product_service = ProductService(session)
        self.inventory_service = InventoryService(session)
        self.stt_service = stt_service or SpeechToTextService()
        self.parser_service = parser_service or CommandParserService()

    @staticmethod
    def _transition_status(command: VoiceCommand, target: CommandStatus) -> None:
        current = CommandStatus(command.status)
        allowed = _ALLOWED_TRANSITIONS[current]
        if target not in allowed:
            raise ConflictError(
                message=f"Invalid command transition from '{current.value}' to '{target.value}'.",
                code="INVALID_COMMAND_STATE",
                details={"current_status": current.value, "target_status": target.value},
            )
        command.status = target.value

    async def create_command(
        self,
        *,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        transcript: str | None = None,
        language: str | None = None,
        response_language: str = "ur",
    ) -> VoiceCommand:
        return await self.repo.create_command(
            business_id=business_id,
            user_id=user_id,
            status=CommandStatus.RECEIVED.value,
            transcript=transcript,
            language=language,
            response_language=response_language,
        )

    async def prepare_sale_preview(
        self,
        *,
        context: BusinessContext,
        user_id: uuid.UUID,
        payload: SaleCreateRequest,
        response_language: str = "ur",
    ) -> CommandResponse:
        """Convert a manual sale form into the same review-before-save command flow."""
        product = await self.product_service.repo.get_by_id(
            business_id=context.business.id,
            product_id=payload.product_id,
        )
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")
        parsed = ParsedCommand(
            intent=CommandIntent.RECORD_SALE,
            product_name=product.name_en,
            quantity=payload.quantity,
            unit=payload.unit_code.value,
            language="en",
        )
        command = await self.create_command(
            business_id=context.business.id,
            user_id=user_id,
            transcript=(
                f"Record sale of {payload.quantity} {payload.unit_code.value} "
                f"{product.name_en}"
            ),
            language="en",
            response_language=response_language,
        )
        command.intent = parsed.intent.value
        command.parsed_payload = {
            "parsed": parsed.model_dump(mode="json"),
            "source": "manual_sale_form",
        }
        self._transition_status(command, CommandStatus.PARSED)
        if not product.is_active:
            return await self.request_clarification(
                command,
                "Archived products cannot receive sales.",
            )
        if payload.unit_code.value != product.unit_code:
            return await self.request_clarification(
                command,
                f"This product is tracked in {product.unit_code}; confirm its unit.",
            )
        if product.selling_price is None:
            return await self.request_clarification(
                command,
                "Set a selling price for this product before recording a sale.",
            )
        if payload.quantity > product.current_stock:
            return await self.request_clarification(
                command,
                f"Only {product.current_stock} {product.unit_code} are available to sell.",
            )
        return await self._preview_via_orchestrator(
            command=command,
            parsed=parsed,
            product=product,
            context=context,
            user_id=user_id,
        )

    async def prepare_restock_preview(
        self,
        *,
        context: BusinessContext,
        user_id: uuid.UUID,
        product_id: uuid.UUID,
        quantity: Decimal,
        unit_cost: Decimal,
        response_language: str = "ur",
    ) -> CommandResponse:
        """Create a reviewed stock-in command from a manual or suggested restock."""
        BusinessService.validate_role(context.membership, (BusinessRole.OWNER,))
        if quantity <= Decimal("0"):
            raise ConflictError(
                message="Restock quantity must be greater than zero.",
                code="INVALID_QUANTITY",
            )
        if unit_cost < Decimal("0"):
            raise ConflictError(
                message="Per-unit cost cannot be negative.",
                code="INVALID_UNIT_COST",
            )
        product = await self.product_service.repo.get_by_id(
            business_id=context.business.id,
            product_id=product_id,
        )
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")
        if not product.is_active and (
            product.archived_at is None
            or datetime.now(UTC) - product.archived_at > timedelta(days=30)
        ):
            raise ConflictError(
                message="This product is outside its 30-day restock recovery window.",
                code="PRODUCT_INACTIVE",
            )
        parsed = ParsedCommand(
            intent=CommandIntent.ADD_STOCK,
            product_name=product.name_en,
            quantity=quantity,
            unit_cost=unit_cost,
            unit=product.unit_code,
            reason_code=StockReasonCode.RESTOCK,
            language="en",
        )
        command = await self.create_command(
            business_id=context.business.id,
            user_id=user_id,
            transcript=f"Restock {quantity} {product.unit_code} {product.name_en}",
            language="en",
            response_language=response_language,
        )
        command.intent = parsed.intent.value
        command.parsed_payload = {
            "parsed": parsed.model_dump(mode="json"),
            "source": "restock_suggestion",
        }
        self._transition_status(command, CommandStatus.PARSED)
        return await self._preview_via_orchestrator(
            command=command,
            parsed=parsed,
            product=product,
            context=context,
            user_id=user_id,
        )

    async def prepare_product_preview(
        self,
        *,
        context: BusinessContext,
        user_id: uuid.UUID,
        payload: ProductCreateRequest,
        response_language: str = "ur",
    ) -> CommandResponse:
        """Stage a manually entered product for the same explicit review and Save flow."""
        if payload.initial_stock > 0:
            BusinessService.validate_role(context.membership, (BusinessRole.OWNER,))
        else:
            BusinessService.validate_role(
                context.membership,
                (BusinessRole.OWNER, BusinessRole.MANAGER),
            )
        match = await self.product_service.match_product(
            context.business.id,
            payload.name,
            include_inactive=True,
        )
        if match.status != "not_found":
            raise ConflictError(
                message=(
                    "A matching product already exists. Choose it from inventory "
                    "to update or restock."
                ),
                code="PRODUCT_ALREADY_EXISTS",
                details={"candidate_ids": [str(item.id) for item in match.candidates]},
            )
        parsed = ParsedCommand(
            intent=CommandIntent.ADD_PRODUCT,
            product_name=payload.name,
            name_ur=payload.name_ur,
            name_en=payload.name_en,
            category=payload.category,
            selling_price=payload.selling_price,
            low_stock_threshold=payload.low_stock_threshold,
            quantity=payload.initial_stock,
            unit_cost=payload.purchase_price,
            unit=payload.unit_code.value,
            language="ur",
        )
        command = await self.create_command(
            business_id=context.business.id,
            user_id=user_id,
            transcript=f"نیا پروڈکٹ درج کریں: {payload.name_ur} / {payload.name_en}",
            language="ur",
            response_language=response_language,
        )
        command.intent = parsed.intent.value
        command.parsed_payload = {
            "parsed": parsed.model_dump(mode="json"),
            "source": "manual_product_form",
            "product_fields": payload.model_dump(mode="json"),
        }
        self._transition_status(command, CommandStatus.PARSED)
        return await self._prepare_unknown_product_confirmation(
            command=command,
            parsed=parsed,
            context=context,
        )

    async def prepare_stock_adjustment_preview(
        self,
        *,
        context: BusinessContext,
        user_id: uuid.UUID,
        payload: StockAdjustmentRequest,
        response_language: str = "ur",
    ) -> CommandResponse:
        """Stage manual stock edits as reviewed commands, just like spoken edits."""
        BusinessService.validate_role(context.membership, (BusinessRole.OWNER,))
        product = await self.product_service.repo.get_by_id(
            business_id=context.business.id,
            product_id=payload.product_id,
        )
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")
        is_add = payload.operation.value == "add_stock"
        recoverable = (
            product.archived_at is not None
            and datetime.now(UTC) - product.archived_at <= timedelta(days=30)
        )
        if not product.is_active and not (is_add and recoverable):
            raise ConflictError(
                message="Archived products cannot receive this stock correction.",
                code="PRODUCT_INACTIVE",
            )
        if payload.unit_code.value != product.unit_code:
            raise ConflictError(
                message=f"This product is tracked in {product.unit_code}.",
                code="UNIT_MISMATCH",
            )
        if (
            payload.operation.value == "set_stock"
            and payload.quantity > product.current_stock
            and payload.unit_cost is None
        ):
            raise ConflictError(
                message="Per-unit cost is required when increasing stock.",
                code="UNIT_COST_REQUIRED",
            )
        intent_map = {
            "add_stock": CommandIntent.ADD_STOCK,
            "remove_stock": CommandIntent.REMOVE_STOCK,
            "set_stock": CommandIntent.SET_STOCK,
        }
        parsed = ParsedCommand(
            intent=intent_map[payload.operation.value],
            product_name=product.name_en,
            quantity=payload.quantity,
            unit_cost=payload.unit_cost,
            unit=payload.unit_code.value,
            reason_code=payload.reason_code,
            reason_note=payload.reason_note or payload.reason,
            language="ur",
        )
        command = await self.create_command(
            business_id=context.business.id,
            user_id=user_id,
            transcript=f"اسٹاک درست کریں: {product.name_ur}",
            language="ur",
            response_language=response_language,
        )
        command.intent = parsed.intent.value
        command.parsed_payload = {
            "parsed": parsed.model_dump(mode="json"),
            "source": "manual_stock_form",
        }
        self._transition_status(command, CommandStatus.PARSED)
        # Service validation below is shared with voice commands before preview is persisted.
        if payload.operation.value == "add_stock":
            if payload.unit_cost is None:
                raise ConflictError(
                    message="Per-unit cost is required.",
                    code="UNIT_COST_REQUIRED",
                )
        elif payload.reason_code is None:
            raise ConflictError(
                message="Choose a reason before reviewing.",
                code="STOCK_REASON_REQUIRED",
            )
        return await self._preview_via_orchestrator(
            command=command,
            parsed=parsed,
            product=product,
            context=context,
            user_id=user_id,
        )

    async def prepare_product_update_preview(
        self,
        *,
        context: BusinessContext,
        user_id: uuid.UUID,
        product_id: uuid.UUID,
        payload: ProductUpdateRequest,
        response_language: str = "ur",
    ) -> CommandResponse:
        BusinessService.validate_role(
            context.membership,
            (BusinessRole.OWNER, BusinessRole.MANAGER),
        )
        product = await self.product_service.repo.get_by_id(
            business_id=context.business.id,
            product_id=product_id,
        )
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")
        if not product.is_active:
            raise ConflictError(
                message="Archived products cannot be edited.",
                code="PRODUCT_INACTIVE",
            )
        values = payload.model_dump(exclude_unset=True, exclude_none=True)
        if not values:
            raise ConflictError(
                message="Choose at least one product detail to update.",
                code="REVIEW_FIELDS_INCOMPLETE",
            )
        parsed = ParsedCommand(
            intent=CommandIntent.UPDATE_PRODUCT,
            product_name=product.name_en,
            name_ur=values.get("name_ur"),
            name_en=values.get("name_en"),
            category=values.get("category"),
            selling_price=values.get("selling_price"),
            low_stock_threshold=values.get("low_stock_threshold"),
            language="ur",
        )
        command = await self.create_command(
            business_id=context.business.id,
            user_id=user_id,
            transcript=f"پروڈکٹ کی تفصیل تبدیل کریں: {product.name_ur}",
            language="ur",
            response_language=response_language,
        )
        command.intent = parsed.intent.value
        command.parsed_payload = {
            "parsed": parsed.model_dump(mode="json"),
            "source": "manual_product_update_form",
        }
        self._transition_status(command, CommandStatus.PARSED)
        return await self._preview_via_orchestrator(
            command=command,
            parsed=parsed,
            product=product,
            context=context,
            user_id=user_id,
        )

    async def process_voice_command(
        self,
        *,
        context: BusinessContext,
        user_id: uuid.UUID,
        audio_bytes: bytes,
        filename: str | None,
        content_type: str | None,
        language_hint: str | None = None,
        response_language: str = "ur",
    ) -> CommandResponse:
        audio_input: AudioInput = self.stt_service.validate_audio(
            content=audio_bytes,
            filename=filename,
            content_type=content_type,
        )
        command = await self.create_command(
            business_id=context.business.id,
            user_id=user_id,
            language=language_hint,
            response_language=response_language,
        )

        try:
            stt_result = await self.stt_service.transcribe_audio(
                audio_input,
                language_hint=language_hint,
            )
        except AppError as exc:
            self._transition_status(command, CommandStatus.FAILED)
            command.error_code = exc.code
            command.clarification_message = exc.message
            await self.session.commit()
            raise

        command.transcript = stt_result.transcript
        command.language = stt_result.detected_language or language_hint
        self._transition_status(command, CommandStatus.TRANSCRIBED)

        return await self._interpret_and_route(
            command=command,
            context=context,
            user_id=user_id,
            language_hint=command.language,
        )

    async def process_text_command(
        self,
        *,
        context: BusinessContext,
        user_id: uuid.UUID,
        text: str,
        language_hint: str | None = None,
        response_language: str = "ur",
    ) -> CommandResponse:
        command = await self.create_command(
            business_id=context.business.id,
            user_id=user_id,
            transcript=text,
            language=language_hint,
            response_language=response_language,
        )
        return await self._interpret_and_route(
            command=command,
            context=context,
            user_id=user_id,
            language_hint=language_hint,
        )

    async def _interpret_and_route(
        self,
        *,
        command: VoiceCommand,
        context: BusinessContext,
        user_id: uuid.UUID,
        language_hint: str | None,
    ) -> CommandResponse:
        """Hand a new command to the LangGraph orchestrator (interpret -> route -> specialist)."""
        return await self._run_orchestrator(
            command=command,
            context=context,
            user_id=user_id,
            phase="preview",
            parsed=None,
            language_hint=language_hint,
        )

    async def _preview_via_orchestrator(
        self,
        *,
        command: VoiceCommand,
        parsed: ParsedCommand,
        product: Product,
        context: BusinessContext,
        user_id: uuid.UUID,
    ) -> CommandResponse:
        """Manual forms enter the same orchestrator -> Inventory Specialist preview path as
        voice, with the product the vendor picked on screen already resolved."""
        return await self._run_orchestrator(
            command=command,
            context=context,
            user_id=user_id,
            phase="preview",
            parsed=parsed,
            resolved_product=product,
        )

    async def _run_orchestrator(
        self,
        *,
        command: VoiceCommand,
        context: BusinessContext,
        user_id: uuid.UUID,
        phase: str,
        parsed: ParsedCommand | None,
        language_hint: str | None = None,
        resolved_product: Product | None = None,
        idempotency_key: str | None = None,
    ) -> CommandResponse:
        """Run the main orchestrator graph, which routes to the bounded specialist agents."""
        from app.modules.agents.orchestrator import run_orchestrator

        return await run_orchestrator(
            workflow=self,
            command=command,
            context=context,
            user_id=user_id,
            phase=phase,
            parsed=parsed,
            language_hint=language_hint,
            resolved_product=resolved_product,
            idempotency_key=idempotency_key,
        )

    async def interpret_command(
        self,
        *,
        command: VoiceCommand,
        context: BusinessContext,
        language_hint: str | None,
    ) -> ParsedCommand:
        """Ask the LLM adapter to interpret the transcript; the result stays untrusted input."""
        assert command.transcript is not None
        known_products = await self.product_service.repo.list_all_for_matching(
            business_id=context.business.id
        )
        ai_context = {
            "language_hint": language_hint,
            "business_type": context.business.business_type,
            "known_product_names": [p.name for p in known_products[:50]],
        }

        try:
            interpretation = await self.parser_service.interpret_transcript(
                command.transcript,
                context=ai_context,
            )
        except AppError as exc:
            self._transition_status(command, CommandStatus.FAILED)
            command.error_code = exc.code
            command.clarification_message = exc.message
            await self.session.commit()
            raise

        parsed = interpretation.parsed
        command.intent = parsed.intent.value
        if parsed.language and not command.language:
            command.language = parsed.language
        command.parsed_payload = {
            "parsed": parsed.model_dump(mode="json"),
            "provider": interpretation.provider_name,
            "is_mock": interpretation.is_mock,
        }
        self._transition_status(command, CommandStatus.PARSED)
        return parsed

    async def _evaluate_and_execute(
        self,
        *,
        command: VoiceCommand,
        parsed: ParsedCommand,
        context: BusinessContext,
        user_id: uuid.UUID,
    ) -> CommandResponse:
        """Re-enter the orchestrator with an already interpreted (or vendor-edited) command."""
        return await self._run_orchestrator(
            command=command,
            context=context,
            user_id=user_id,
            phase="preview",
            parsed=parsed,
        )

    async def run_product_task(
        self,
        *,
        command: VoiceCommand,
        parsed: ParsedCommand,
        context: BusinessContext,
        user_id: uuid.UUID,
        resolved_product: Product | None = None,
    ) -> CommandResponse:
        """Inventory-specialist task bound to one product: resolve, validate, then preview.

        ``resolved_product`` is only ever a product loaded from the database for this
        business (e.g. a clarified candidate); it is never taken from model output.
        """
        if resolved_product is not None:
            return await self._validate_and_execute_for_product(
                command=command,
                parsed=parsed,
                product=resolved_product,
                context=context,
                user_id=user_id,
            )

        if not parsed.product_name:
            return await self.request_clarification(
                command,
                "Which product would you like to work with?",
            )

        match = await self.resolve_product(
            context.business.id,
            parsed.product_name,
            include_inactive=parsed.intent == CommandIntent.ADD_STOCK,
        )
        if match.status == "ambiguous":
            names = ", ".join(p.name for p in match.candidates[:5])
            payload = dict(command.parsed_payload or {})
            payload["candidates"] = [
                {"id": str(p.id), "name": p.name, "unit_code": p.unit_code}
                for p in match.candidates
            ]
            command.parsed_payload = payload
            return await self.request_clarification(
                command,
                f"Multiple products match '{parsed.product_name}': {names}. "
                "Which one do you mean?",
            )

        if match.status == "not_found":
            if parsed.intent in (
                CommandIntent.ADD_PRODUCT,
                CommandIntent.ADD_STOCK,
                CommandIntent.SET_STOCK,
            ):
                return await self._prepare_unknown_product_confirmation(
                    command=command,
                    parsed=parsed,
                    context=context,
                )
            return await self.request_clarification(
                command,
                f"'{parsed.product_name}' does not exist in your product list.",
            )

        assert match.product is not None
        return await self._validate_and_execute_for_product(
            command=command,
            parsed=parsed,
            product=match.product,
            context=context,
            user_id=user_id,
        )

    async def _prepare_unknown_product_confirmation(
        self,
        *,
        command: VoiceCommand,
        parsed: ParsedCommand,
        context: BusinessContext,
    ) -> CommandResponse:
        assert parsed.product_name is not None
        missing_fields: list[str] = []
        if parsed.intent in (CommandIntent.ADD_STOCK, CommandIntent.SET_STOCK):
            if parsed.quantity is None:
                missing_fields.append("quantity")
            if parsed.quantity is not None and (
                parsed.quantity < Decimal("0")
                or (
                    parsed.intent == CommandIntent.ADD_STOCK
                    and parsed.quantity <= Decimal("0")
                )
            ):
                return await self.request_clarification(
                    command,
                    "Please provide a valid positive quantity.",
                    pending_fields=["quantity"],
                )

        unit = self.parser_service.extract_unit(parsed)
        if unit is None:
            missing_fields.append("unit")
        if not parsed.name_ur:
            missing_fields.append("name_ur")
        if not parsed.name_en:
            missing_fields.append("name_en")

        initial_stock = parsed.quantity if parsed.quantity is not None else Decimal("0")
        if parsed.selling_price is None:
            missing_fields.append("selling_price")
        if initial_stock > Decimal("0") and parsed.unit_cost is None:
            missing_fields.append("unit_cost")
        if missing_fields:
            return await self.request_clarification(
                command,
                missing_details_question(
                    product_name=parsed.product_name,
                    fields=missing_fields,
                    unit=unit.value if unit else None,
                    language=command.response_language,
                    new_product=True,
                ),
                pending_fields=missing_fields,
                message_is_localized=True,
            )
        assert unit is not None
        if parsed.intent in (CommandIntent.ADD_STOCK, CommandIntent.SET_STOCK) or (
            initial_stock > Decimal("0")
        ):
            allowed_roles = (BusinessRole.OWNER,)
        else:
            allowed_roles = (BusinessRole.OWNER, BusinessRole.MANAGER)
        BusinessService.validate_role(context.membership, allowed_roles)

        display_name = parsed.product_name.strip()
        payload = dict(command.parsed_payload or {})
        payload["pending_confirmation"] = {
            "action": "create_product",
            "product_name": display_name,
            "name_ur": parsed.name_ur,
            "name_en": parsed.name_en,
            "unit_code": unit.value,
            "initial_stock": str(initial_stock),
            "purchase_price": str(parsed.unit_cost) if parsed.unit_cost is not None else None,
            "selling_price": str(parsed.selling_price),
        }
        command.parsed_payload = payload
        return await self.request_product_confirmation(
            command,
            f"{display_name} does not exist in your product list. Would you like to create it?",
        )

    async def _validate_and_execute_for_product(
        self,
        *,
        command: VoiceCommand,
        parsed: ParsedCommand,
        product: Product,
        context: BusinessContext,
        user_id: uuid.UUID,
    ) -> CommandResponse:
        if parsed.intent == CommandIntent.CORRECT_SALE:
            return await self._prepare_sale_correction(
                command=command, parsed=parsed, product=product, context=context
            )
        recoverable_restock = (
            parsed.intent == CommandIntent.ADD_STOCK
            and product.archived_at is not None
            and datetime.now(UTC) - product.archived_at <= timedelta(days=30)
        )
        if not product.is_active and not recoverable_restock:
            return await self.request_clarification(
                command,
                f"'{product.name}' is currently inactive and cannot be modified.",
            )

        if parsed.intent == CommandIntent.UPDATE_PRODUCT:
            BusinessService.validate_role(
                context.membership,
                (BusinessRole.OWNER, BusinessRole.MANAGER),
            )
            changes = self._product_changes(parsed)
            if not changes:
                return await self.request_clarification(
                    command,
                    "Which detail should I change: name, category, selling price, "
                    "or low-stock threshold?",
                )
            payload = dict(command.parsed_payload or {})
            payload["parsed"] = parsed.model_dump(mode="json")
            payload["review"] = {
                "action": "update_product",
                "product_id": str(product.id),
                "product_name_ur": product.name_ur,
                "product_name_en": product.name_en,
                "before": {
                    key: (
                        str(getattr(product, key))
                        if isinstance(getattr(product, key), Decimal)
                        else getattr(product, key)
                    )
                    for key in changes
                },
                "after": {
                    key: str(value) if isinstance(value, Decimal) else value
                    for key, value in changes.items()
                },
            }
            command.parsed_payload = payload
            self._transition_status(command, CommandStatus.AWAITING_REVIEW)
            command.clarification_message = None
            await self.session.commit()
            await self.session.refresh(command)
            return CommandResponse.model_validate(command)

        if parsed.intent in (
            CommandIntent.ADD_STOCK,
            CommandIntent.REMOVE_STOCK,
            CommandIntent.SET_STOCK,
        ):
            BusinessService.validate_role(context.membership, (BusinessRole.OWNER,))

        if parsed.intent in (CommandIntent.ADD_STOCK, CommandIntent.SET_STOCK) and (
            parsed.intent == CommandIntent.ADD_STOCK
            or (
                parsed.quantity is not None
                and parsed.quantity > product.current_stock
            )
        ):
            additions: dict[str, Any] = {}
            if parsed.unit is None:
                additions["unit"] = product.unit_code
            if parsed.unit_cost is None and product.purchase_price is not None:
                additions["unit_cost"] = Decimal(product.purchase_price)
            if additions:
                parsed = parsed.model_copy(update=additions)
            unit = self.parser_service.extract_unit(parsed)
            missing_fields = []
            if parsed.quantity is None:
                missing_fields.append("quantity")
            if unit is None:
                missing_fields.append("unit")
            requires_cost = parsed.intent == CommandIntent.ADD_STOCK or (
                parsed.intent == CommandIntent.SET_STOCK
                and parsed.quantity is not None
                and parsed.quantity > product.current_stock
            )
            if requires_cost and parsed.unit_cost is None:
                missing_fields.append("unit_cost")
            if unit is not None and unit.value != product.unit_code:
                return await self.request_clarification(
                    command,
                    f"'{product.name}' is tracked in '{product.unit_code}', not '{unit.value}'. "
                    "Please clarify the quantity in the configured unit.",
                    pending_fields=["unit", "quantity"],
                )
            if missing_fields:
                return await self.request_clarification(
                    command,
                    missing_details_question(
                        product_name=product.name_en,
                        fields=missing_fields,
                        unit=product.unit_code,
                        language=command.response_language,
                    ),
                    pending_fields=missing_fields,
                    message_is_localized=True,
                )

        if parsed.intent in (
            CommandIntent.ADD_STOCK,
            CommandIntent.REMOVE_STOCK,
            CommandIntent.SET_STOCK,
            CommandIntent.RECORD_SALE,
        ):
            if parsed.quantity is None:
                return await self.request_clarification(
                    command,
                    f"Please specify the quantity for {product.name}.",
                )
            if parsed.intent in (CommandIntent.REMOVE_STOCK, CommandIntent.SET_STOCK):
                if parsed.reason_code is None:
                    return await self.request_clarification(
                        command,
                        "Why is this stock changing: entry mistake, household use, spoiled, "
                        "expired, count correction, or other?",
                    )
                if parsed.reason_code == StockReasonCode.SALE:
                    return await self.request_clarification(
                        command,
                        "For a customer sale, say how many units were sold "
                        "so the sale is recorded.",
                    )
                if parsed.reason_code in (
                    StockReasonCode.RESTOCK,
                    StockReasonCode.OPENING_BALANCE,
                ):
                    return await self.request_clarification(
                        command,
                        "Choose a reason for reducing or correcting stock, or record it as a sale.",
                    )
                if parsed.reason_code == StockReasonCode.OTHER and not parsed.reason_note:
                    return await self.request_clarification(
                        command,
                        "Please add a short note for the other stock-change reason.",
                    )
                if parsed.reason_code == StockReasonCode.OTHER:
                    if parsed.other_classification is None:
                        payload = dict(command.parsed_payload or {})
                        payload["awaiting"] = "other_classification"
                        command.parsed_payload = payload
                        return await self.request_clarification(
                            command,
                            "Was this stock sold to a customer? Answer sale or non-sale.",
                            pending_fields=["other_classification"],
                        )
                    if parsed.other_classification == "sale":
                        sold = (
                            parsed.quantity
                            if parsed.intent == CommandIntent.REMOVE_STOCK
                            else Decimal(product.current_stock) - parsed.quantity
                        )
                        if sold <= Decimal("0"):
                            return await self.request_clarification(
                                command,
                                "A sale must reduce stock. Check the quantity or choose "
                                "non-sale.",
                            )
                        # A sale is recorded in the sales ledger, keeping the custom note.
                        parsed = parsed.model_copy(
                            update={
                                "intent": CommandIntent.RECORD_SALE,
                                "quantity": sold,
                                "reason_code": StockReasonCode.SALE,
                            }
                        )
                        command.intent = parsed.intent.value
            if parsed.intent in (
                CommandIntent.ADD_STOCK,
                CommandIntent.REMOVE_STOCK,
                CommandIntent.RECORD_SALE,
            ) and (
                parsed.quantity <= Decimal("0")
            ):
                return await self.request_clarification(
                    command,
                    "Quantity must be greater than zero.",
                )
            if parsed.intent == CommandIntent.SET_STOCK and parsed.quantity < Decimal("0"):
                return await self.request_clarification(
                    command,
                    "Target stock cannot be negative.",
                )
            if (
                parsed.intent == CommandIntent.REMOVE_STOCK
                and parsed.quantity > product.current_stock
            ):
                return await self.request_clarification(
                    command,
                    f"Only {product.current_stock} {product.unit_code} are currently available.",
                )
            if (
                parsed.intent == CommandIntent.RECORD_SALE
                and parsed.quantity > product.current_stock
            ):
                return await self.request_clarification(
                    command,
                    f"Only {product.current_stock} {product.unit_code} are available to sell.",
                )
            if parsed.intent == CommandIntent.RECORD_SALE and product.selling_price is None:
                return await self.request_clarification(
                    command,
                    f"Set a selling price for {product.name} before recording a sale.",
                )
            unit = self.parser_service.extract_unit(parsed)
            if unit is None and parsed.intent == CommandIntent.RECORD_SALE:
                unit = UnitCode(product.unit_code)
            if unit is None:
                return await self.request_clarification(
                    command,
                    f"Please confirm the unit for {product.name} (configured unit: "
                    f"{product.unit_code}).",
                )
            if unit.value != product.unit_code:
                return await self.request_clarification(
                    command,
                    f"'{product.name}' is tracked in '{product.unit_code}', not '{unit.value}'. "
                    "Please clarify the quantity in the configured unit.",
                )

        if parsed.intent in (
            CommandIntent.ADD_STOCK,
            CommandIntent.REMOVE_STOCK,
            CommandIntent.SET_STOCK,
            CommandIntent.RECORD_SALE,
        ):
            if (
                parsed.intent == CommandIntent.SET_STOCK
                and parsed.quantity is not None
                and parsed.quantity > product.current_stock
                and parsed.unit_cost is None
            ):
                return await self.request_clarification(
                    command,
                    f"What is the cost per {product.unit_code} for the added stock?",
                )
            return await self.request_review(
                command=command,
                parsed=parsed,
                product=product,
                context=context,
            )

        return await self.execute_command(
            command=command,
            parsed=parsed,
            product=product,
            context=context,
            user_id=user_id,
        )

    async def resolve_product(
        self,
        business_id: uuid.UUID,
        product_name: str,
        *,
        include_inactive: bool = False,
    ) -> ProductMatchResult:
        return await self.product_service.match_product(
            business_id,
            product_name,
            include_inactive=include_inactive,
        )

    async def _get_reviewed_product(
        self,
        *,
        business_id: uuid.UUID,
        payload: dict[str, Any],
        product_name: str | None,
        for_update: bool = False,
    ) -> Product | None:
        review = payload.get("review") or {}
        raw_product_id = review.get("product_id")
        if raw_product_id:
            try:
                product_id = uuid.UUID(str(raw_product_id))
            except ValueError as exc:
                raise ConflictError(
                    message="Reviewed product reference is invalid. Review the command again.",
                    code="PRODUCT_REVIEW_STALE",
                ) from exc
            if for_update:
                product = await self.product_service.repo.get_by_id_for_update(
                    business_id=business_id,
                    product_id=product_id,
                )
            else:
                product = await self.product_service.repo.get_by_id(
                    business_id=business_id,
                    product_id=product_id,
                )
            if product is None:
                raise ConflictError(
                    message="The reviewed product no longer exists. Review the command again.",
                    code="PRODUCT_REVIEW_STALE",
                )
            return product
        if not product_name:
            return None
        match = await self.resolve_product(business_id, product_name)
        if match.status != "exact":
            return None
        return match.product

    @staticmethod
    def _pick_affected_sale(
        candidates: list[Any],
        quantity: Decimal,
        selected_sale_id: str | None,
    ) -> Any | None:
        """Identify the mistaken sale without guessing: owner's pick, or a unique match."""
        if selected_sale_id:
            return next((sale for sale in candidates if str(sale.id) == selected_sale_id), None)
        if len(candidates) == 1:
            return candidates[0]
        exact = [sale for sale in candidates if Decimal(sale.quantity) == quantity]
        return exact[0] if len(exact) == 1 else None

    async def _ask_which_sale(
        self,
        command: VoiceCommand,
        candidates: list[Any],
        parsed: ParsedCommand,
    ) -> CommandResponse:
        payload = dict(command.parsed_payload or {})
        payload["parsed"] = parsed.model_dump(mode="json")
        payload["sale_candidates"] = [
            {
                "id": str(sale.id),
                "quantity": str(sale.quantity),
                "unit_code": sale.unit_code,
                "total_amount": str(sale.total_amount),
                "created_at": sale.created_at.isoformat(),
            }
            for sale in candidates
        ]
        payload.pop("selected_sale_id", None)
        command.parsed_payload = payload
        lines = "; ".join(
            f"{index}) {sale.quantity} {sale.unit_code} ({sale.created_at:%d-%m %H:%M})"
            for index, sale in enumerate(candidates, start=1)
        )
        return await self.request_clarification(
            command,
            f"Which sale was the mistake? Reply with its number: {lines}.",
            pending_fields=["sale_candidate"],
        )

    async def _prepare_sale_correction(
        self,
        *,
        command: VoiceCommand,
        parsed: ParsedCommand,
        product: Product,
        context: BusinessContext,
    ) -> CommandResponse:
        """Owner-only: preview reducing/voiding one identified sale and restoring stock."""
        BusinessService.validate_role(context.membership, (BusinessRole.OWNER,))
        if parsed.quantity is None or parsed.quantity <= Decimal("0"):
            return await self.request_clarification(
                command, f"How many {product.unit_code} should be taken off the sale?"
            )
        sale_service = SaleService(self.session)
        candidates = await sale_service.list_correction_candidates(
            business_id=context.business.id,
            product_id=product.id,
            min_quantity=parsed.quantity,
        )
        selected = (command.parsed_payload or {}).get("selected_sale_id")
        sale = self._pick_affected_sale(candidates, parsed.quantity, selected)
        if sale is None:
            if not candidates:
                return await self.request_clarification(
                    command,
                    f"No recorded sale of {product.name} has at least {parsed.quantity} "
                    f"{product.unit_code}.",
                )
            return await self._ask_which_sale(command, candidates, parsed)
        return await self._sale_correction_review(
            command=command,
            parsed=parsed,
            sale=sale,
            corrected_quantity=Decimal(sale.quantity) - parsed.quantity,
            product=product,
        )

    async def _sale_correction_review(
        self,
        *,
        command: VoiceCommand,
        parsed: ParsedCommand,
        sale: Any,
        corrected_quantity: Decimal,
        product: Product,
    ) -> CommandResponse:
        restored = Decimal(sale.quantity) - corrected_quantity
        payload = dict(command.parsed_payload or {})
        payload["parsed"] = parsed.model_dump(mode="json")
        payload.pop("sale_candidates", None)
        payload["review"] = {
            "action": "sale_correction",
            "sale_id": str(sale.id),
            "product_id": str(product.id),
            "product_name_ur": sale.product_name_ur,
            "product_name_en": sale.product_name_en,
            "unit_code": sale.unit_code,
            "sale_created_at": sale.created_at.isoformat(),
            "previous_quantity": str(sale.quantity),
            "corrected_quantity": str(corrected_quantity),
            "previous_total": str(sale.total_amount),
            "corrected_total": str(
                (Decimal(sale.unit_price) * corrected_quantity).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            ),
            "stock_before": str(product.current_stock),
            "stock_after": str(Decimal(product.current_stock) + restored),
            "sales_quantity_change": str(-restored),
        }
        command.parsed_payload = payload
        command.intent = CommandIntent.CORRECT_SALE.value
        if CommandStatus(command.status) != CommandStatus.PARSED:
            self._transition_status(command, CommandStatus.PARSED)
        self._transition_status(command, CommandStatus.AWAITING_REVIEW)
        command.clarification_message = None
        await self.session.commit()
        await self.session.refresh(command)
        return CommandResponse.model_validate(command)

    async def prepare_sale_correction_preview(
        self,
        *,
        context: BusinessContext,
        user_id: uuid.UUID,
        sale_id: uuid.UUID,
        corrected_quantity: Decimal,
        reason_note: str | None = None,
        response_language: str = "ur",
    ) -> CommandResponse:
        """Manual sales-history form: preview voiding or reducing one sale."""
        BusinessService.validate_role(context.membership, (BusinessRole.OWNER,))
        sale = await SaleService(self.session).repo.get_sale(
            business_id=context.business.id, sale_id=sale_id
        )
        if sale is None:
            raise NotFoundError(message="Sale not found.", code="SALE_NOT_FOUND")
        if corrected_quantity < Decimal("0") or corrected_quantity >= Decimal(sale.quantity):
            raise ConflictError(
                message="The corrected quantity must be lower than the recorded quantity.",
                code="INVALID_SALE_CORRECTION",
            )
        product = await self.product_service.repo.get_by_id(
            business_id=context.business.id, product_id=sale.product_id
        )
        assert product is not None
        parsed = ParsedCommand(
            intent=CommandIntent.CORRECT_SALE,
            product_name=product.name_en or product.name,
            quantity=Decimal(sale.quantity) - corrected_quantity,
            unit=sale.unit_code,
            reason_note=reason_note,
            language="ur",
        )
        command = await self.create_command(
            business_id=context.business.id,
            user_id=user_id,
            transcript=f"فروخت درست کریں: {sale.product_name_ur}",
            language="ur",
            response_language=response_language,
        )
        command.parsed_payload = {"source": "manual_sale_correction_form"}
        return await self._sale_correction_review(
            command=command,
            parsed=parsed,
            sale=sale,
            corrected_quantity=corrected_quantity,
            product=product,
        )

    async def select_candidate(
        self,
        *,
        context: BusinessContext,
        user_id: uuid.UUID,
        command_id: uuid.UUID,
        candidate_id: uuid.UUID,
    ) -> CommandResponse:
        """Vendor picks one of the server-offered candidates (product or sale) on screen."""
        command = await self.repo.get_by_id_for_update(
            business_id=context.business.id, command_id=command_id
        )
        if command is None:
            raise NotFoundError(message="Command not found.", code="COMMAND_NOT_FOUND")
        if command.user_id != user_id:
            raise ForbiddenError(
                message="You can only answer your own pending commands.",
                code="COMMAND_OWNERSHIP_MISMATCH",
            )
        if CommandStatus(command.status) != CommandStatus.NEEDS_CLARIFICATION:
            raise ConflictError(
                message=f"Command in status '{command.status}' has nothing to choose.",
                code="INVALID_COMMAND_STATE",
            )
        payload = dict(command.parsed_payload or {})
        prior = ParsedCommand.model_validate(payload.get("parsed") or {})
        wanted = str(candidate_id)
        if any(item.get("id") == wanted for item in payload.get("sale_candidates") or []):
            payload["selected_sale_id"] = wanted
            command.parsed_payload = payload
            self._transition_status(command, CommandStatus.PARSED)
            command.clarification_message = None
            return await self._run_orchestrator(
                command=command,
                context=context,
                user_id=user_id,
                phase="preview",
                parsed=prior,
            )
        if any(item.get("id") == wanted for item in payload.get("candidates") or []):
            product = await self.product_service.repo.get_by_id(
                business_id=context.business.id, product_id=candidate_id
            )
            if product is None:
                raise ConflictError(
                    message="The selected product no longer exists.",
                    code="PRODUCT_REVIEW_STALE",
                )
            payload.pop("candidates", None)
            prior.product_name = product.name
            payload["parsed"] = prior.model_dump(mode="json")
            command.parsed_payload = payload
            self._transition_status(command, CommandStatus.PARSED)
            command.clarification_message = None
            return await self._run_orchestrator(
                command=command,
                context=context,
                user_id=user_id,
                phase="preview",
                parsed=prior,
                resolved_product=product,
            )
        raise ConflictError(
            message="That choice was not offered for this command.",
            code="INVALID_CANDIDATE",
        )

    @staticmethod
    def _affected_sale_ids(command: VoiceCommand) -> list[uuid.UUID] | None:
        review = (command.parsed_payload or {}).get("review") or {}
        affected = review.get("affected_sales") or []
        return [uuid.UUID(item["sale_id"]) for item in affected] or None

    async def request_clarification(
        self,
        command: VoiceCommand,
        message: str,
        *,
        pending_fields: list[str] | None = None,
        message_is_localized: bool = False,
    ) -> CommandResponse:
        self._transition_status(command, CommandStatus.NEEDS_CLARIFICATION)
        if pending_fields is not None:
            payload = dict(command.parsed_payload or {})
            payload["pending_fields"] = pending_fields
            command.parsed_payload = payload
        command.clarification_message = (
            message
            if message_is_localized
            else localize_clarification(message, command.response_language)
        )
        await self.session.commit()
        await self.session.refresh(command)
        return CommandResponse.model_validate(command)

    async def request_review(
        self,
        *,
        command: VoiceCommand,
        parsed: ParsedCommand,
        product: Product,
        context: BusinessContext,
    ) -> CommandResponse:
        """Persist an editable preview; no inventory or sales mutation occurs here."""
        previous = Decimal(product.current_stock)
        quantity = Decimal(parsed.quantity or Decimal("0"))
        if parsed.intent == CommandIntent.ADD_STOCK:
            next_stock = previous + quantity
        elif parsed.intent in (CommandIntent.RECORD_SALE, CommandIntent.REMOVE_STOCK):
            next_stock = previous - quantity
        elif parsed.intent == CommandIntent.SET_STOCK:
            next_stock = quantity
        else:
            next_stock = previous

        payload = dict(command.parsed_payload or {})
        payload["parsed"] = parsed.model_dump(mode="json")
        payload["review"] = {
            "product_id": str(product.id),
            "product_name_ur": product.name_ur,
            "product_name_en": product.name_en,
            "unit_code": product.unit_code,
            "stock_before": str(previous),
            "stock_after": str(next_stock),
        }
        if parsed.intent in (CommandIntent.ADD_STOCK, CommandIntent.SET_STOCK) and (
            parsed.intent == CommandIntent.ADD_STOCK or next_stock > previous
        ):
            previous_unit_cost = (
                Decimal(product.purchase_price)
                if product.purchase_price is not None
                else None
            )
            proposed_unit_cost = (
                Decimal(parsed.unit_cost) if parsed.unit_cost is not None else None
            )
            payload["review"].update(
                {
                    "unit_cost_before": (
                        str(previous_unit_cost) if previous_unit_cost is not None else None
                    ),
                    "unit_cost_after": (
                        str(proposed_unit_cost) if proposed_unit_cost is not None else None
                    ),
                    "unit_cost_changed": previous_unit_cost != proposed_unit_cost,
                }
            )
        if parsed.intent == CommandIntent.RECORD_SALE:
            assert product.selling_price is not None
            unit_price = Decimal(product.selling_price)
            total = (unit_price * quantity).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )
            payload["review"]["sale"] = {
                "quantity": str(quantity),
                "unit_price": str(unit_price),
                "total_amount": str(total),
                "currency": context.business.default_currency or "PKR",
            }
        if parsed.reason_code == StockReasonCode.ENTRY_MISTAKE and parsed.intent in (
            CommandIntent.REMOVE_STOCK,
            CommandIntent.SET_STOCK,
        ):
            corrected_quantity = (
                quantity
                if parsed.intent == CommandIntent.REMOVE_STOCK
                else max(Decimal("0"), previous - quantity)
            )
            sale_service = SaleService(self.session)
            selected = (command.parsed_payload or {}).get("selected_sale_id")
            candidates = await sale_service.list_correction_candidates(
                business_id=context.business.id,
                product_id=product.id,
                min_quantity=corrected_quantity,
            )
            affected = self._pick_affected_sale(candidates, corrected_quantity, selected)
            if affected is None and corrected_quantity > Decimal("0"):
                if not candidates:
                    raise ConflictError(
                        message=(
                            "No single recorded sale covers this correction. "
                            "Correct the individual sales from sales history."
                        ),
                        code="SALE_CORRECTION_EXCEEDS_HISTORY",
                        details={"requested_correction": str(corrected_quantity)},
                    )
                return await self._ask_which_sale(command, candidates, parsed)
            available_sales = await sale_service.repo.sum_correctable_sales_quantity(
                business_id=context.business.id,
                product_id=product.id,
            )
            if affected is not None:
                payload["review"]["affected_sales"] = [
                    {
                        "sale_id": str(affected.id),
                        "quantity": str(affected.quantity),
                        "created_at": affected.created_at.isoformat(),
                    }
                ]
            if available_sales < corrected_quantity:
                raise ConflictError(
                    message=(
                        "Recorded sales are smaller than this correction. "
                        "Select the affected sale quantity."
                    ),
                    code="SALE_CORRECTION_EXCEEDS_HISTORY",
                    details={
                        "recorded_sales": str(available_sales),
                        "requested_correction": str(corrected_quantity),
                    },
                )
            payload["review"]["sales_quantity_change"] = str(-corrected_quantity)
        if parsed.intent == CommandIntent.UPDATE_PRODUCT:
            changes = self._product_changes(parsed)
            payload["review"]["before"] = {
                field: (
                    str(getattr(product, field))
                    if isinstance(getattr(product, field), Decimal)
                    else getattr(product, field)
                )
                for field in changes
            }
            payload["review"]["changes"] = {
                key: str(value) if isinstance(value, Decimal) else value
                for key, value in changes.items()
            }
        command.parsed_payload = payload
        self._transition_status(command, CommandStatus.AWAITING_REVIEW)
        command.clarification_message = None
        await self.session.commit()
        await self.session.refresh(command)
        return CommandResponse.model_validate(command)

    @staticmethod
    def _product_changes(parsed: ParsedCommand) -> dict[str, Any]:
        changes: dict[str, Any] = {}
        for key in ("name_ur", "name_en", "category", "selling_price", "low_stock_threshold"):
            value = getattr(parsed, key)
            if value is not None:
                changes[key] = value
        return changes

    async def request_product_confirmation(
        self,
        command: VoiceCommand,
        message: str,
    ) -> CommandResponse:
        self._transition_status(command, CommandStatus.AWAITING_CONFIRMATION)
        command.clarification_message = message
        await self.session.commit()
        await self.session.refresh(command)
        return CommandResponse.model_validate(command)

    async def clarify_command(
        self,
        *,
        context: BusinessContext,
        user_id: uuid.UUID,
        command_id: uuid.UUID,
        answer: str,
        response_language: str | None = None,
    ) -> CommandResponse:
        command = await self.repo.get_by_id_for_update(
            business_id=context.business.id,
            command_id=command_id,
        )
        if command is None:
            raise NotFoundError(message="Command not found.", code="COMMAND_NOT_FOUND")
        if command.user_id != user_id:
            raise ForbiddenError(
                message="You can only clarify your own pending commands.",
                code="COMMAND_OWNERSHIP_MISMATCH",
            )
        if CommandStatus(command.status) != CommandStatus.NEEDS_CLARIFICATION:
            raise ConflictError(
                message=f"Command in status '{command.status}' cannot be clarified.",
                code="INVALID_COMMAND_STATE",
            )

        payload_dict = dict(command.parsed_payload or {})
        raw_parsed = payload_dict.get("parsed") or {}
        prior_parsed = ParsedCommand.model_validate(raw_parsed)
        if response_language in {"ur", "en", "ro"}:
            command.response_language = response_language
        pending_fields = payload_dict.get("pending_fields") or []
        candidates = payload_dict.get("candidates") or []

        # 0a. The vendor is choosing which recorded sale was the mistake (by number).
        sale_candidates = payload_dict.get("sale_candidates") or []
        if sale_candidates:
            choice = _parse_choice_number(answer)
            if choice is not None and 1 <= choice <= len(sale_candidates):
                return await self.select_candidate(
                    context=context,
                    user_id=user_id,
                    command_id=command_id,
                    candidate_id=uuid.UUID(sale_candidates[choice - 1]["id"]),
                )

        # 0b. The vendor is saying whether an "other" stock reduction was a customer sale.
        if payload_dict.get("awaiting") == "other_classification":
            classification = _parse_sale_classification(answer)
            if classification is not None:
                prior_parsed.other_classification = classification
                payload_dict.pop("awaiting", None)
                payload_dict.pop("pending_fields", None)
                payload_dict["parsed"] = prior_parsed.model_dump(mode="json")
                command.parsed_payload = payload_dict
                command.clarification_message = None
                self._transition_status(command, CommandStatus.PARSED)
                return await self._run_orchestrator(
                    command=command,
                    context=context,
                    user_id=user_id,
                    phase="preview",
                    parsed=prior_parsed,
                )

        # 1. If we were resolving ambiguous product candidates, match the answer against them
        if candidates:
            norm_answer = normalize_name(answer)
            matched_candidate: Product | None = None
            direct_match = await self.resolve_product(context.business.id, answer)
            if direct_match.status == "exact" and direct_match.product is not None:
                matched_candidate = direct_match.product
            else:
                hits: list[dict[str, Any]] = []
                for cand in candidates:
                    if normalize_name(str(cand["name"])) in norm_answer:
                        hits.append(cand)
                if len(hits) == 1:
                    matched_candidate = await self.product_service.repo.get_by_id(
                        business_id=context.business.id,
                        product_id=uuid.UUID(hits[0]["id"]),
                    )

            if matched_candidate is not None:
                self._transition_status(command, CommandStatus.PARSED)
                prior_parsed.product_name = matched_candidate.name
                prior_parsed.needs_clarification = False
                payload_dict.pop("candidates", None)
                payload_dict["parsed"] = prior_parsed.model_dump(mode="json")
                command.parsed_payload = payload_dict
                command.clarification_message = None
                return await self._run_orchestrator(
                    command=command,
                    context=context,
                    user_id=user_id,
                    phase="preview",
                    parsed=prior_parsed,
                    resolved_product=matched_candidate,
                )

        # 2. Otherwise interpret the combined context + clarification answer
        combined_text = (
            f"{command.transcript or ''} {answer}".strip()
            if prior_parsed.intent != CommandIntent.UNKNOWN
            else answer
        )
        command.transcript = combined_text
        self._transition_status(command, CommandStatus.PARSED)

        interpretation = await self.parser_service.interpret_transcript(
            combined_text,
            context={
                "language_hint": command.language,
                "pending_fields": pending_fields,
                "prior_intent": prior_parsed.intent.value,
                "prior_product_name": prior_parsed.product_name,
            },
        )
        interpreted = interpretation.parsed
        fields_to_update = pending_fields or [
            "product_name",
            "name_ur",
            "name_en",
            "selling_price",
            "category",
            "low_stock_threshold",
            "reason_code",
            "quantity",
            "unit_cost",
            "unit",
            "reason",
            "reason_note",
            "other_classification",
            "report_period",
            "week_start",
        ]
        updates: dict[str, Any] = {}
        for field in fields_to_update:
            value = getattr(interpreted, field, None)
            if value is not None:
                updates[field] = value
        if len(pending_fields) == 1 and pending_fields[0] in {
            "quantity",
            "unit_cost",
            "selling_price",
        } and pending_fields[0] not in updates:
            numeric_answer = _single_numeric_answer(answer)
            if numeric_answer is not None:
                updates[pending_fields[0]] = numeric_answer
        updates["intent"] = (
            interpreted.intent
            if interpreted.intent != CommandIntent.UNKNOWN
            else prior_parsed.intent
        )
        updates["language"] = interpreted.language or prior_parsed.language
        new_parsed = prior_parsed.model_copy(update=updates)
        command.intent = new_parsed.intent.value
        payload_dict["parsed"] = new_parsed.model_dump(mode="json")
        payload_dict.pop("candidates", None)
        payload_dict.pop("pending_fields", None)
        command.parsed_payload = payload_dict
        command.clarification_message = None

        return await self._evaluate_and_execute(
            command=command,
            parsed=new_parsed,
            context=context,
            user_id=user_id,
        )

    async def confirm_command(
        self,
        *,
        context: BusinessContext,
        user_id: uuid.UUID,
        command_id: uuid.UUID,
        confirmed: bool,
    ) -> CommandResponse:
        command = await self.repo.get_by_id_for_update(
            business_id=context.business.id,
            command_id=command_id,
        )
        if command is None:
            raise NotFoundError(message="Command not found.", code="COMMAND_NOT_FOUND")
        if command.user_id != user_id:
            raise ForbiddenError(
                message="You can only confirm your own pending commands.",
                code="COMMAND_OWNERSHIP_MISMATCH",
            )
        if CommandStatus(command.status) != CommandStatus.AWAITING_CONFIRMATION:
            raise ConflictError(
                message=f"Command in status '{command.status}' cannot be confirmed.",
                code="INVALID_COMMAND_STATE",
            )

        if not confirmed:
            self._transition_status(command, CommandStatus.CANCELLED)
            command.clarification_message = "Operation cancelled by vendor."
            await self.session.commit()
            await self.session.refresh(command)
            return CommandResponse.model_validate(command)

        payload_dict = dict(command.parsed_payload or {})
        pending = payload_dict.get("pending_confirmation")
        if not pending or pending.get("action") != "create_product":
            self._transition_status(command, CommandStatus.FAILED)
            command.error_code = "INVALID_PENDING_CONFIRMATION"
            await self.session.commit()
            raise ConflictError(
                message="Pending confirmation payload is missing or invalid.",
                code="INVALID_PENDING_CONFIRMATION",
            )

        initial_stock = Decimal(str(pending["initial_stock"]))
        BusinessService.validate_role(
            context.membership,
            (BusinessRole.OWNER,)
            if initial_stock > Decimal("0")
            else (BusinessRole.OWNER, BusinessRole.MANAGER),
        )
        self._transition_status(command, CommandStatus.AWAITING_REVIEW)
        command.clarification_message = None
        payload_dict["review"] = {
            "action": "create_product",
            "product_name": pending["product_name"],
            "name_ur": pending.get("name_ur"),
            "name_en": pending.get("name_en"),
            "unit_code": pending["unit_code"],
            "initial_stock": pending["initial_stock"],
            "purchase_price": pending.get("purchase_price"),
            "selling_price": pending.get("selling_price"),
        }
        command.parsed_payload = payload_dict
        await self.session.commit()
        await self.session.refresh(command)
        return CommandResponse.model_validate(command)

    async def review_command(
        self,
        *,
        context: BusinessContext,
        user_id: uuid.UUID,
        command_id: uuid.UUID,
        transcript: str | None,
        parsed: ParsedCommand | None,
    ) -> CommandResponse:
        command = await self.repo.get_by_id_for_update(
            business_id=context.business.id,
            command_id=command_id,
        )
        if command is None:
            raise NotFoundError(message="Command not found.", code="COMMAND_NOT_FOUND")
        if command.user_id != user_id:
            raise ForbiddenError(
                message="You can only review your own pending commands.",
                code="COMMAND_OWNERSHIP_MISMATCH",
            )
        if CommandStatus(command.status) not in (
            CommandStatus.AWAITING_REVIEW,
            CommandStatus.NEEDS_CLARIFICATION,
        ):
            raise ConflictError(
                message=f"Command in status '{command.status}' cannot be reviewed or corrected.",
                code="INVALID_COMMAND_STATE",
            )

        if transcript is not None:
            command.transcript = transcript
        if parsed is None:
            assert command.transcript is not None
            interpretation = await self.parser_service.interpret_transcript(
                command.transcript,
                context={"language_hint": command.language},
            )
            parsed = interpretation.parsed

        command.intent = parsed.intent.value
        payload = dict(command.parsed_payload or {})
        payload["parsed"] = parsed.model_dump(mode="json")
        command.parsed_payload = payload

        pending = payload.get("pending_confirmation")
        if pending and pending.get("action") == "create_product":
            if parsed.intent not in (
                CommandIntent.ADD_PRODUCT,
                CommandIntent.ADD_STOCK,
                CommandIntent.SET_STOCK,
            ):
                return await self.request_clarification(
                    command,
                    "Confirm whether you want to list this product or set its opening stock.",
                )
            if CommandStatus(command.status) == CommandStatus.NEEDS_CLARIFICATION:
                self._transition_status(command, CommandStatus.PARSED)
            unit = self.parser_service.extract_unit(parsed)
            if not parsed.product_name or unit is None:
                return await self.request_clarification(
                    command,
                    "Please confirm the product name and unit before saving.",
                )
            if not parsed.name_ur or not parsed.name_en or parsed.selling_price is None:
                return await self.request_clarification(
                    command,
                    "Please provide both Urdu and English product names and its selling price.",
                )
            quantity = parsed.quantity or Decimal("0")
            if quantity < Decimal("0") or (
                parsed.intent == CommandIntent.ADD_STOCK and quantity <= Decimal("0")
            ):
                return await self.request_clarification(
                    command,
                    "Opening stock must be zero or a positive amount.",
                )
            if quantity > Decimal("0") and parsed.unit_cost is None:
                return await self.request_clarification(
                    command,
                    "Please provide the purchase cost per unit for the opening stock.",
                )
            pending.update(
                {
                    "product_name": parsed.product_name,
                    "name_ur": parsed.name_ur,
                    "name_en": parsed.name_en,
                    "unit_code": unit.value,
                    "initial_stock": str(quantity),
                    "purchase_price": (
                        str(parsed.unit_cost) if parsed.unit_cost is not None else None
                    ),
                    "selling_price": str(parsed.selling_price),
                }
            )
            payload["pending_confirmation"] = pending
            payload["review"] = {
                "action": "create_product",
                **pending,
            }
            command.parsed_payload = payload
            if CommandStatus(command.status) == CommandStatus.PARSED:
                self._transition_status(command, CommandStatus.AWAITING_REVIEW)
            await self.session.commit()
            await self.session.refresh(command)
            return CommandResponse.model_validate(command)

        self._transition_status(command, CommandStatus.PARSED)
        return await self._evaluate_and_execute(
            command=command,
            parsed=parsed,
            context=context,
            user_id=user_id,
        )

    async def save_reviewed_command(
        self,
        *,
        context: BusinessContext,
        user_id: uuid.UUID,
        command_id: uuid.UUID,
        idempotency_key: str,
    ) -> CommandResponse:
        command = await self.repo.get_by_id_for_update(
            business_id=context.business.id,
            command_id=command_id,
        )
        if command is None:
            raise NotFoundError(message="Command not found.", code="COMMAND_NOT_FOUND")
        if command.user_id != user_id:
            raise ForbiddenError(
                message="You can only save your own reviewed commands.",
                code="COMMAND_OWNERSHIP_MISMATCH",
            )

        payload = dict(command.parsed_payload or {})
        if CommandStatus(command.status) == CommandStatus.EXECUTED:
            if payload.get("save_idempotency_key") == idempotency_key:
                return CommandResponse.model_validate(command)
            raise ConflictError(
                message="This command has already been saved.",
                code="COMMAND_ALREADY_SAVED",
            )
        if CommandStatus(command.status) != CommandStatus.AWAITING_REVIEW:
            raise ConflictError(
                message=f"Command in status '{command.status}' cannot be saved.",
                code="INVALID_COMMAND_STATE",
            )

        stored_key = payload.get("save_idempotency_key")
        if stored_key is not None and stored_key != idempotency_key:
            raise ConflictError(
                message="This reviewed command is already bound to a different Save request.",
                code="IDEMPOTENCY_PAYLOAD_MISMATCH",
            )

        parsed_data = payload.get("parsed")
        if not parsed_data:
            raise ConflictError(
                message="Reviewed command fields are missing.",
                code="REVIEW_DATA_MISSING",
            )
        parsed = ParsedCommand.model_validate(parsed_data)
        payload["save_idempotency_key"] = idempotency_key
        command.parsed_payload = payload

        # Save is routed through the orchestrator to the specialist that owns the action.
        return await self._run_orchestrator(
            command=command,
            context=context,
            user_id=user_id,
            phase="save",
            parsed=parsed,
            idempotency_key=idempotency_key,
        )

    async def save_reviewed_operation(
        self,
        *,
        command: VoiceCommand,
        parsed: ParsedCommand,
        context: BusinessContext,
        user_id: uuid.UUID,
        idempotency_key: str,
    ) -> CommandResponse:
        """Revalidate the reviewed payload against current data and commit it atomically."""
        payload = dict(command.parsed_payload or {})
        pending = payload.get("pending_confirmation")
        review = payload.get("review") or {}

        if review.get("action") == "sale_correction":
            BusinessService.validate_role(context.membership, (BusinessRole.OWNER,))
            command_id = command.id
            try:
                result = await SaleService(self.session).correct_sale(
                    business_id=context.business.id,
                    user_id=user_id,
                    sale_id=uuid.UUID(review["sale_id"]),
                    corrected_quantity=Decimal(review["corrected_quantity"]),
                    expected_previous_quantity=Decimal(review["previous_quantity"]),
                    reason_note=parsed.reason_note,
                    voice_command_id=command_id,
                    commit=False,
                )
            except AppError:
                await self.session.rollback()
                raise
            self._transition_status(command, CommandStatus.EXECUTED)
            payload["execution_result"] = result
            command.parsed_payload = payload
            await self.session.commit()
            await self.session.refresh(command)
            return CommandResponse.model_validate(command)

        if pending and pending.get("action") == "create_product":
            if parsed.intent not in (
                CommandIntent.ADD_PRODUCT,
                CommandIntent.ADD_STOCK,
                CommandIntent.SET_STOCK,
            ):
                raise ConflictError(
                    message=(
                        "The reviewed action is not a product listing or opening stock operation."
                    ),
                    code="UNSUPPORTED_REVIEW_OPERATION",
                )
            unit = self.parser_service.extract_unit(parsed)
            if not parsed.product_name or unit is None:
                raise ConflictError(
                    message="A product name and configured unit are required before saving.",
                    code="REVIEW_FIELDS_INCOMPLETE",
                )
            quantity = parsed.quantity or Decimal("0")
            if not parsed.name_ur or not parsed.name_en or parsed.selling_price is None:
                raise ConflictError(
                    message=(
                        "Urdu name, English name, and selling price are required before saving."
                    ),
                    code="REVIEW_FIELDS_INCOMPLETE",
                )
            if quantity > Decimal("0") and parsed.unit_cost is None:
                raise ConflictError(
                    message="Per-unit purchase cost is required for opening stock.",
                    code="UNIT_COST_REQUIRED",
                )
            BusinessService.validate_role(
                context.membership,
                (BusinessRole.OWNER,)
                if quantity > Decimal("0")
                else (BusinessRole.OWNER, BusinessRole.MANAGER),
            )
            match = await self.resolve_product(
                context.business.id,
                parsed.product_name,
                include_inactive=True,
            )
            if match.status != "not_found":
                raise ConflictError(
                    message="A product with this name now exists or is ambiguous. Review it again.",
                    code="PRODUCT_REVIEW_STALE",
                )
            manual_fields = payload.get("product_fields") or {}
            creation_fields = {
                **manual_fields,
                "name": parsed.name_en,
                "name_ur": parsed.name_ur,
                "name_en": parsed.name_en,
                "category": parsed.category,
                "unit_code": unit,
                "initial_stock": quantity,
                "low_stock_threshold": parsed.low_stock_threshold,
                "purchase_price": parsed.unit_cost,
                "selling_price": parsed.selling_price,
            }
            created = await self.product_service.create_product(
                context.business.id,
                ProductCreateRequest.model_validate(creation_fields),
                user_id=user_id,
                voice_command_id=command.id,
                commit=False,
            )
            result: dict[str, Any] = {
                "action": "product_created",
                "product_id": str(created.id),
                "product_name_ur": created.name_ur,
                "product_name_en": created.name_en,
                "unit_code": created.unit_code,
                "current_stock": str(created.current_stock),
            }
            self._transition_status(command, CommandStatus.EXECUTED)
            payload["execution_result"] = result
            command.parsed_payload = payload
            await self.session.commit()
            await self.session.refresh(command)
            return CommandResponse.model_validate(command)

        if parsed.intent == CommandIntent.RECORD_SALE:
            if not parsed.product_name or parsed.quantity is None:
                raise ConflictError(
                    message="A product and sale quantity are required before saving.",
                    code="REVIEW_FIELDS_INCOMPLETE",
                )
            product = await self._get_reviewed_product(
                business_id=context.business.id,
                payload=payload,
                product_name=parsed.product_name,
                for_update=True,
            )
            if product is None:
                raise ConflictError(
                    message="The reviewed product could not be resolved uniquely. Review it again.",
                    code="PRODUCT_REVIEW_STALE",
                )
            unit = self.parser_service.extract_unit(parsed)
            if unit is None:
                unit = UnitCode(product.unit_code)
            if unit is None or unit.value != product.unit_code:
                raise ConflictError(
                    message=f"Confirm the configured product unit: {product.unit_code}.",
                    code="UNIT_MISMATCH",
                )
            if parsed.quantity <= Decimal("0"):
                raise ConflictError(
                    message="Sale quantity must be greater than zero.",
                    code="INVALID_QUANTITY",
                )
            review = payload.get("review") or {}
            sale_preview = review.get("sale") or {}
            if product.selling_price is None or (
                Decimal(str(review.get("stock_before", product.current_stock)))
                != Decimal(product.current_stock)
                or Decimal(str(sale_preview.get("unit_price", product.selling_price)))
                != Decimal(product.selling_price)
            ):
                raise ConflictError(
                    message="Stock or selling price changed after preview. Review this sale again.",
                    code="PRODUCT_REVIEW_STALE",
                )
            if product.current_stock < parsed.quantity:
                raise InsufficientStockError(
                    available_stock=str(product.current_stock),
                    requested_quantity=str(parsed.quantity),
                )
            sale = await SaleService(self.session).record_sale(
                business_id=context.business.id,
                user_id=user_id,
                payload=SaleCreateRequest(
                    product_id=product.id,
                    quantity=parsed.quantity,
                    unit_code=unit,
                ),
                idempotency_key=idempotency_key,
                voice_command_id=command.id,
            )
            self._transition_status(command, CommandStatus.EXECUTED)
            payload["execution_result"] = {
                "action": "sale_recorded",
                "sale": sale.model_dump(mode="json"),
            }
            command.parsed_payload = payload
            await self.session.commit()
            await self.session.refresh(command)
            return CommandResponse.model_validate(command)

        if parsed.intent == CommandIntent.UPDATE_PRODUCT:
            BusinessService.validate_role(
                context.membership,
                (BusinessRole.OWNER, BusinessRole.MANAGER),
            )
            if not parsed.product_name:
                raise ConflictError(
                    message="A product name is required before saving.",
                    code="REVIEW_FIELDS_INCOMPLETE",
                )
            product = await self._get_reviewed_product(
                business_id=context.business.id,
                payload=payload,
                product_name=parsed.product_name,
                for_update=True,
            )
            if product is None or not product.is_active:
                raise ConflictError(
                    message="The reviewed product could not be resolved uniquely. Review it again.",
                    code="PRODUCT_REVIEW_STALE",
                )
            changes = self._product_changes(parsed)
            if not changes:
                raise ConflictError(
                    message="At least one product field must be changed.",
                    code="REVIEW_FIELDS_INCOMPLETE",
                )
            before = (payload.get("review") or {}).get("before") or {}
            for field_name, prior_value in before.items():
                current_value = getattr(product, field_name)
                current_text = (
                    str(current_value) if isinstance(current_value, Decimal) else current_value
                )
                if current_text != prior_value:
                    raise ConflictError(
                        message="A product field changed after preview. Review the update again.",
                        code="PRODUCT_REVIEW_STALE",
                    )
            updated = await self.product_service.update_product(
                context.business.id,
                product.id,
                ProductUpdateRequest(**changes),
                commit=False,
            )
            self._transition_status(command, CommandStatus.EXECUTED)
            payload["execution_result"] = {
                "action": "product_updated",
                "product": updated.model_dump(mode="json"),
            }
            command.parsed_payload = payload
            await self.session.commit()
            await self.session.refresh(command)
            return CommandResponse.model_validate(command)

        if parsed.intent not in (
            CommandIntent.ADD_STOCK,
            CommandIntent.REMOVE_STOCK,
            CommandIntent.SET_STOCK,
        ):
            raise ConflictError(
                message="This reviewed operation is not a supported stock change.",
                code="UNSUPPORTED_REVIEW_OPERATION",
            )
        BusinessService.validate_role(context.membership, (BusinessRole.OWNER,))
        if not parsed.product_name:
            raise ConflictError(
                message="A product name is required before saving.",
                code="REVIEW_FIELDS_INCOMPLETE",
            )
        product = await self._get_reviewed_product(
            business_id=context.business.id,
            payload=payload,
            product_name=parsed.product_name,
            for_update=True,
        )
        if product is None:
            raise ConflictError(
                message="The reviewed product could not be resolved uniquely. Review it again.",
                code="PRODUCT_REVIEW_STALE",
            )
        recoverable_restock = (
            parsed.intent == CommandIntent.ADD_STOCK
            and product.archived_at is not None
            and datetime.now(UTC) - product.archived_at <= timedelta(days=30)
        )
        if not product.is_active and not recoverable_restock:
            raise ConflictError(
                message="Archived products cannot receive stock changes.",
                code="PRODUCT_INACTIVE",
            )
        reviewed_stock = (payload.get("review") or {}).get("stock_before")
        if reviewed_stock is not None and Decimal(str(reviewed_stock)) != Decimal(
            product.current_stock
        ):
            raise ConflictError(
                message="Stock changed after preview. Review this stock operation again.",
                code="PRODUCT_REVIEW_STALE",
            )
        unit = self.parser_service.extract_unit(parsed)
        if unit is None or unit.value != product.unit_code:
            raise ConflictError(
                message=f"Confirm the configured product unit: {product.unit_code}.",
                code="UNIT_MISMATCH",
            )
        if parsed.quantity is None:
            raise ConflictError(
                message="A quantity is required before saving.",
                code="REVIEW_FIELDS_INCOMPLETE",
            )
        if (
            parsed.intent in (CommandIntent.ADD_STOCK, CommandIntent.REMOVE_STOCK)
            and parsed.quantity <= 0
        ):
            raise ConflictError(
                message="Quantity must be greater than zero.",
                code="INVALID_QUANTITY",
            )
        if parsed.intent == CommandIntent.SET_STOCK and parsed.quantity < 0:
            raise ConflictError(
                message="Stock cannot be negative.",
                code="NEGATIVE_STOCK_PROHIBITED",
            )
        if parsed.intent in (CommandIntent.REMOVE_STOCK, CommandIntent.SET_STOCK):
            if parsed.reason_code is None:
                raise ConflictError(
                    message="Choose a stock-change reason before saving.",
                    code="STOCK_REASON_REQUIRED",
                )
            if parsed.reason_code == StockReasonCode.SALE:
                raise ConflictError(
                    message="Customer sales must be saved as sales, not stock corrections.",
                    code="SALE_REASON_NOT_ALLOWED",
                )
            if parsed.reason_code in (
                StockReasonCode.RESTOCK,
                StockReasonCode.OPENING_BALANCE,
            ):
                raise ConflictError(
                    message="Choose a non-sale correction reason before saving.",
                    code="STOCK_REASON_INVALID",
                )
            if parsed.reason_code == StockReasonCode.OTHER and not parsed.reason_note:
                raise ConflictError(
                    message="Add a short note for the other stock-change reason.",
                    code="STOCK_REASON_NOTE_REQUIRED",
                )
        requires_cost = parsed.intent == CommandIntent.ADD_STOCK or (
            parsed.intent == CommandIntent.SET_STOCK
            and parsed.quantity > product.current_stock
        )
        if requires_cost and parsed.unit_cost is None:
            raise ConflictError(
                message="Per-unit cost is required for received stock.",
                code="UNIT_COST_REQUIRED",
            )

        return await self.execute_command(
            command=command,
            parsed=parsed,
            product=product,
            context=context,
            user_id=user_id,
        )

    async def cancel_command(
        self,
        *,
        context: BusinessContext,
        user_id: uuid.UUID,
        command_id: uuid.UUID,
    ) -> CommandResponse:
        command = await self.repo.get_by_id_for_update(
            business_id=context.business.id,
            command_id=command_id,
        )
        if command is None:
            raise NotFoundError(message="Command not found.", code="COMMAND_NOT_FOUND")
        if command.user_id != user_id:
            raise ForbiddenError(
                message="You can only cancel your own commands.",
                code="COMMAND_OWNERSHIP_MISMATCH",
            )

        self._transition_status(command, CommandStatus.CANCELLED)
        command.clarification_message = "Command cancelled."
        await self.session.commit()
        await self.session.refresh(command)
        return CommandResponse.model_validate(command)

    async def execute_command(
        self,
        *,
        command: VoiceCommand,
        parsed: ParsedCommand,
        product: Product | None,
        context: BusinessContext,
        user_id: uuid.UUID,
    ) -> CommandResponse:
        payload_dict = dict(command.parsed_payload or {})
        execution_result: dict[str, Any]
        # Read before any rollback: a rolled-back session expires ORM attributes, and lazy
        # reloading them outside an awaited call fails under asyncio.
        command_id = command.id
        business_id = context.business.id

        try:
            if parsed.intent == CommandIntent.ADD_STOCK:
                assert product is not None and parsed.quantity is not None
                adj = await self.inventory_service.add_stock(
                    business_id=context.business.id,
                    user_id=user_id,
                    product_id=product.id,
                    quantity=parsed.quantity,
                    unit_code=product.unit_code,
                    unit_cost=parsed.unit_cost,
                    reason_code=parsed.reason_code or StockReasonCode.RESTOCK,
                    reason_note=parsed.reason_note or parsed.reason,
                    reason=parsed.reason or "voice_command",
                    voice_command_id=command.id,
                    commit=False,
                )
                execution_result = adj.model_dump(mode="json")

            elif parsed.intent == CommandIntent.REMOVE_STOCK:
                assert product is not None and parsed.quantity is not None
                if parsed.reason_code == StockReasonCode.ENTRY_MISTAKE:
                    adj = await SaleService(self.session).correct_entry_mistake_sales_and_stock(
                        business_id=context.business.id,
                        user_id=user_id,
                        product_id=product.id,
                        quantity=parsed.quantity,
                        unit_code=product.unit_code,
                        reason_note=parsed.reason_note or parsed.reason,
                        voice_command_id=command.id,
                        commit=False,
                        sale_ids=self._affected_sale_ids(command),
                    )
                else:
                    adj = await self.inventory_service.remove_stock(
                        business_id=context.business.id,
                        user_id=user_id,
                        product_id=product.id,
                        quantity=parsed.quantity,
                        unit_code=product.unit_code,
                        reason_code=parsed.reason_code,
                        reason_note=parsed.reason_note or parsed.reason,
                        reason=parsed.reason or "voice_command",
                        voice_command_id=command.id,
                        commit=False,
                    )
                execution_result = adj.model_dump(mode="json")

            elif parsed.intent == CommandIntent.SET_STOCK:
                assert product is not None and parsed.quantity is not None
                if (
                    parsed.reason_code == StockReasonCode.ENTRY_MISTAKE
                    and parsed.quantity < product.current_stock
                ):
                    adj = await SaleService(self.session).correct_entry_mistake_sales_and_stock(
                        business_id=context.business.id,
                        user_id=user_id,
                        product_id=product.id,
                        quantity=product.current_stock - parsed.quantity,
                        unit_code=product.unit_code,
                        reason_note=parsed.reason_note or parsed.reason,
                        voice_command_id=command.id,
                        commit=False,
                        sale_ids=self._affected_sale_ids(command),
                    )
                else:
                    adj = await self.inventory_service.set_stock(
                        business_id=context.business.id,
                        user_id=user_id,
                        product_id=product.id,
                        target_stock=parsed.quantity,
                        unit_code=product.unit_code,
                        unit_cost=parsed.unit_cost,
                        reason_code=parsed.reason_code,
                        reason_note=parsed.reason_note or parsed.reason,
                        reason=parsed.reason or "voice_command",
                        voice_command_id=command.id,
                        commit=False,
                    )
                execution_result = adj.model_dump(mode="json")

            elif parsed.intent == CommandIntent.CHECK_STOCK:
                assert product is not None
                checked = await self.inventory_service.check_stock(
                    business_id=context.business.id,
                    product_id=product.id,
                )
                execution_result = {
                    "product_id": str(checked.id),
                    "product_name": checked.name,
                    "product_name_ur": product.name_ur,
                    "product_name_en": product.name_en,
                    "current_stock": str(checked.current_stock),
                    "unit_code": checked.unit_code,
                }

            elif parsed.intent == CommandIntent.CHECK_LOW_STOCK:
                low_items = await self.inventory_service.get_low_stock(context.business.id)
                execution_result = {
                    "low_stock_count": len(low_items),
                    "items": [item.model_dump(mode="json") for item in low_items],
                }

            elif parsed.intent == CommandIntent.LIST_PRODUCTS:
                listed = await self.product_service.search_products(
                    context.business.id,
                    page=1,
                    page_size=20,
                )
                execution_result = {
                    "total": listed.total,
                    "items": [
                        {
                            "id": str(p.id),
                            "name": p.name,
                            "current_stock": str(p.current_stock),
                            "unit_code": p.unit_code,
                        }
                        for p in listed.items
                    ],
                }

            elif parsed.intent == CommandIntent.GET_INVENTORY_SUMMARY:
                summary = await self.inventory_service.get_inventory_summary(context.business.id)
                execution_result = summary.model_dump(mode="json")

            elif parsed.intent == CommandIntent.GET_SALES_REPORT:
                from app.modules.analytics.sales_reports import get_sales_report

                report = await get_sales_report(
                    period_type=parsed.report_period or "weekly",
                    period_date=None,
                    week_start=parsed.week_start or context.business.report_week_start or "monday",
                    context=context,
                    session=self.session,
                )
                execution_result = report.model_dump(mode="json")

            elif parsed.intent == CommandIntent.GET_RESTOCK_SUGGESTIONS:
                from app.modules.analytics.restock import _get_suggestions

                suggestions = await _get_suggestions(
                    context=context,
                    session=self.session,
                )
                execution_result = {
                    "count": len(suggestions),
                    "items": [item.model_dump(mode="json") for item in suggestions],
                }

            elif parsed.intent == CommandIntent.ADD_PRODUCT:
                assert product is not None
                execution_result = {
                    "product_id": str(product.id),
                    "product_name": product.name,
                    "already_existed": True,
                }

            else:
                return await self.request_clarification(
                    command,
                    "This command cannot be executed automatically.",
                )
        except AppError as exc:
            # Roll back any partial uncommitted work, then persist failure state cleanly
            await self.session.rollback()
            refetched = await self.repo.get_by_id_for_update(
                business_id=business_id,
                command_id=command_id,
            )
            if refetched is not None:
                refetched.status = CommandStatus.FAILED.value
                refetched.error_code = exc.code
                refetched.clarification_message = exc.message
                await self.session.commit()
            raise

        self._transition_status(command, CommandStatus.EXECUTED)
        command.clarification_message = None
        payload_dict["execution_result"] = execution_result
        command.parsed_payload = payload_dict
        await self.session.commit()
        await self.session.refresh(command)
        return CommandResponse.model_validate(command)

    async def get_command_status(
        self,
        *,
        business_id: uuid.UUID,
        command_id: uuid.UUID,
    ) -> CommandResponse:
        command = await self.repo.get_by_id(business_id=business_id, command_id=command_id)
        if command is None:
            raise NotFoundError(message="Command not found.", code="COMMAND_NOT_FOUND")
        return CommandResponse.model_validate(command)

    async def get_command_history(
        self,
        *,
        business_id: uuid.UUID,
        status: CommandStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[CommandResponse]:
        items, total = await self.repo.list_history(
            business_id=business_id,
            status=status.value if status else None,
            page=page,
            page_size=page_size,
        )
        return PaginatedResponse[CommandResponse](
            items=[CommandResponse.model_validate(item) for item in items],
            total=total,
            page=page,
            page_size=page_size,
        )


_URDU_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_NUMBER_WORDS = {
    "one": 1, "first": 1, "ek": 1, "pehla": 1, "pehli": 1, "ایک": 1, "پہلی": 1, "پہلا": 1,
    "two": 2, "second": 2, "do": 2, "doosra": 2, "doosri": 2, "دو": 2, "دوسری": 2, "دوسرا": 2,
    "three": 3, "third": 3, "teen": 3, "teesra": 3, "teesri": 3, "تین": 3, "تیسری": 3,
    "four": 4, "fourth": 4, "char": 4, "chaar": 4, "چار": 4,
    "five": 5, "fifth": 5, "paanch": 5, "panch": 5, "پانچ": 5,
}


def _parse_choice_number(answer: str) -> int | None:
    """Read a numbered choice such as "2", "۲", "number 2", "doosri" or "second"."""
    text = answer.translate(_URDU_DIGITS).lower()
    digits = re.findall(r"\d+", text)
    if len(digits) == 1:
        return int(digits[0])
    words = {_NUMBER_WORDS[w] for w in re.findall(r"[\w']+", text) if w in _NUMBER_WORDS}
    return words.pop() if len(words) == 1 else None


def _single_numeric_answer(answer: str) -> Decimal | None:
    text = answer.translate(_URDU_DIGITS)
    text = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", text)
    numbers = re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])", text)
    if len(numbers) != 1:
        return None
    return Decimal(numbers[0])


_NON_SALE_MARKERS = (
    "non-sale", "non sale", "nonsale", "not sale", "not a sale", "not sold", "no",
    "nahi", "nahin", "nai", "فروخت نہیں", "نہیں", "بیچا نہیں",
)
_SALE_MARKERS = (
    "sale", "sold", "yes", "haan", "han", "ji", "becha", "bika", "فروخت", "ہاں", "بیچا",
)


def _parse_sale_classification(answer: str) -> str | None:
    """Return "sale" / "non_sale" for a yes/no style answer, or None if unclear."""
    text = f" {re.sub(r'[^\w\s-]', ' ', answer.strip().lower())} "
    for marker in _NON_SALE_MARKERS:
        if f" {marker} " in text or (not marker.isascii() and marker in text):
            return "non_sale"
    for marker in _SALE_MARKERS:
        if f" {marker} " in text or (not marker.isascii() and marker in text):
            return "sale"
    return None
