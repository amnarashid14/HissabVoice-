"""CommandOrchestrationService managing the full voice/text command lifecycle."""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.modules.ai.schemas import ParsedCommand
from app.modules.ai.service import CommandParserService
from app.modules.business.service import BusinessContext, BusinessService
from app.modules.commands.models import VoiceCommand
from app.modules.commands.repository import CommandRepository
from app.modules.commands.schemas import CommandResponse
from app.modules.inventory.service import InventoryService
from app.modules.products.models import Product
from app.modules.products.schemas import ProductCreateRequest
from app.modules.products.service import ProductMatchResult, ProductService
from app.modules.voice.provider import AudioInput
from app.modules.voice.service import SpeechToTextService
from app.shared.enums import BusinessRole, CommandIntent, CommandStatus, UnitCode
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
            CommandStatus.EXECUTED,
            CommandStatus.FAILED,
            CommandStatus.CANCELLED,
        }
    ),
    CommandStatus.AWAITING_CONFIRMATION: frozenset(
        {
            CommandStatus.EXECUTED,
            CommandStatus.CANCELLED,
            CommandStatus.FAILED,
            CommandStatus.NEEDS_CLARIFICATION,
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
    ) -> VoiceCommand:
        return await self.repo.create_command(
            business_id=business_id,
            user_id=user_id,
            status=CommandStatus.RECEIVED.value,
            transcript=transcript,
            language=language,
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
    ) -> CommandResponse:
        command = await self.create_command(
            business_id=context.business.id,
            user_id=user_id,
            transcript=text,
            language=language_hint,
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

        return await self._evaluate_and_execute(
            command=command,
            parsed=parsed,
            context=context,
            user_id=user_id,
        )

    async def _evaluate_and_execute(
        self,
        *,
        command: VoiceCommand,
        parsed: ParsedCommand,
        context: BusinessContext,
        user_id: uuid.UUID,
    ) -> CommandResponse:
        if parsed.intent == CommandIntent.UNKNOWN or parsed.needs_clarification:
            return await self.request_clarification(
                command,
                parsed.clarification_question
                or "Could you please clarify the product, quantity, or unit?",
            )

        # Read-only portfolio intents do not require resolving a single product
        if parsed.intent in (
            CommandIntent.CHECK_LOW_STOCK,
            CommandIntent.LIST_PRODUCTS,
            CommandIntent.GET_INVENTORY_SUMMARY,
        ):
            return await self.execute_command(
                command=command,
                parsed=parsed,
                product=None,
                context=context,
                user_id=user_id,
            )

        if not parsed.product_name:
            return await self.request_clarification(
                command,
                "Which product would you like to work with?",
            )

        match = await self.resolve_product(context.business.id, parsed.product_name)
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
        if parsed.intent in (CommandIntent.ADD_STOCK, CommandIntent.SET_STOCK):
            if parsed.quantity is None:
                return await self.request_clarification(
                    command,
                    f"'{parsed.product_name}' does not exist yet. What quantity would you like "
                    "to start with?",
                )
            if parsed.quantity < Decimal("0") or (
                parsed.intent == CommandIntent.ADD_STOCK and parsed.quantity <= Decimal("0")
            ):
                return await self.request_clarification(
                    command,
                    "Please provide a valid positive quantity.",
                )

        unit = self.parser_service.extract_unit(parsed)
        if unit is None:
            return await self.request_clarification(
                command,
                f"'{parsed.product_name}' is not in your product list. "
                "Please specify a valid unit (piece, packet, box, kg, gram, litre, ml, dozen).",
            )

        BusinessService.validate_role(
            context.membership, (BusinessRole.OWNER, BusinessRole.MANAGER)
        )

        initial_stock = parsed.quantity if parsed.quantity is not None else Decimal("0")
        display_name = parsed.product_name.strip()
        payload = dict(command.parsed_payload or {})
        payload["pending_confirmation"] = {
            "action": "create_product",
            "product_name": display_name,
            "unit_code": unit.value,
            "initial_stock": str(initial_stock),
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
        if not product.is_active:
            return await self.request_clarification(
                command,
                f"'{product.name}' is currently inactive and cannot be modified.",
            )

        if parsed.intent in (
            CommandIntent.ADD_STOCK,
            CommandIntent.REMOVE_STOCK,
            CommandIntent.SET_STOCK,
        ):
            if parsed.quantity is None:
                return await self.request_clarification(
                    command,
                    f"Please specify the quantity for {product.name}.",
                )
            if parsed.intent in (CommandIntent.ADD_STOCK, CommandIntent.REMOVE_STOCK) and (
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

            unit = self.parser_service.extract_unit(parsed)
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
    ) -> ProductMatchResult:
        return await self.product_service.match_product(business_id, product_name)

    async def request_clarification(
        self,
        command: VoiceCommand,
        message: str,
    ) -> CommandResponse:
        self._transition_status(command, CommandStatus.NEEDS_CLARIFICATION)
        command.clarification_message = message
        await self.session.commit()
        await self.session.refresh(command)
        return CommandResponse.model_validate(command)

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
        candidates = payload_dict.get("candidates") or []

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
                return await self._validate_and_execute_for_product(
                    command=command,
                    parsed=prior_parsed,
                    product=matched_candidate,
                    context=context,
                    user_id=user_id,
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
            context={"language_hint": command.language},
        )
        new_parsed = interpretation.parsed
        command.intent = new_parsed.intent.value
        payload_dict["parsed"] = new_parsed.model_dump(mode="json")
        payload_dict.pop("candidates", None)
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

        BusinessService.validate_role(
            context.membership, (BusinessRole.OWNER, BusinessRole.MANAGER)
        )

        # Revalidate staleness before execution: did product appear while awaiting confirmation?
        product_name = str(pending["product_name"])
        unit_code = UnitCode(str(pending["unit_code"]))
        initial_stock = Decimal(str(pending["initial_stock"]))

        recheck = await self.resolve_product(context.business.id, product_name)
        if recheck.status == "exact" and recheck.product is not None:
            # Product was created concurrently; revalidate and apply stock safely if unit matches
            if recheck.product.unit_code != unit_code.value:
                return await self.request_clarification(
                    command,
                    f"'{recheck.product.name}' already exists with unit "
                    f"'{recheck.product.unit_code}'. Please clarify.",
                )
            if initial_stock > Decimal("0"):
                parsed = ParsedCommand.model_validate(payload_dict.get("parsed") or {})
                return await self.execute_command(
                    command=command,
                    parsed=parsed,
                    product=recheck.product,
                    context=context,
                    user_id=user_id,
                )
            self._transition_status(command, CommandStatus.EXECUTED)
            payload_dict["execution_result"] = {
                "product_id": str(recheck.product.id),
                "product_name": recheck.product.name,
                "already_existed": True,
            }
            command.parsed_payload = payload_dict
            await self.session.commit()
            await self.session.refresh(command)
            return CommandResponse.model_validate(command)

        created = await self.product_service.create_product(
            context.business.id,
            ProductCreateRequest(
                name=product_name,
                unit_code=unit_code,
                initial_stock=initial_stock,
            ),
            user_id=user_id,
            voice_command_id=command.id,
            commit=False,
        )
        self._transition_status(command, CommandStatus.EXECUTED)
        command.clarification_message = None
        payload_dict["execution_result"] = {
            "action": "product_created",
            "product_id": str(created.id),
            "product_name": created.name,
            "unit_code": created.unit_code,
            "current_stock": str(created.current_stock),
        }
        command.parsed_payload = payload_dict
        await self.session.commit()
        await self.session.refresh(command)
        return CommandResponse.model_validate(command)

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

        try:
            if parsed.intent == CommandIntent.ADD_STOCK:
                assert product is not None and parsed.quantity is not None
                adj = await self.inventory_service.add_stock(
                    business_id=context.business.id,
                    user_id=user_id,
                    product_id=product.id,
                    quantity=parsed.quantity,
                    unit_code=product.unit_code,
                    reason=parsed.reason or "voice_command",
                    voice_command_id=command.id,
                    commit=False,
                )
                execution_result = adj.model_dump(mode="json")

            elif parsed.intent == CommandIntent.REMOVE_STOCK:
                assert product is not None and parsed.quantity is not None
                adj = await self.inventory_service.remove_stock(
                    business_id=context.business.id,
                    user_id=user_id,
                    product_id=product.id,
                    quantity=parsed.quantity,
                    unit_code=product.unit_code,
                    reason=parsed.reason or "voice_command",
                    voice_command_id=command.id,
                    commit=False,
                )
                execution_result = adj.model_dump(mode="json")

            elif parsed.intent == CommandIntent.SET_STOCK:
                assert product is not None and parsed.quantity is not None
                adj = await self.inventory_service.set_stock(
                    business_id=context.business.id,
                    user_id=user_id,
                    product_id=product.id,
                    target_stock=parsed.quantity,
                    unit_code=product.unit_code,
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
                business_id=context.business.id,
                command_id=command.id,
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
