"""HistoryService combining stock movement and voice command audit timelines."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.commands.service import CommandOrchestrationService
from app.modules.history.schemas import HistoryEventResponse
from app.modules.inventory.service import InventoryService


class HistoryService:
    """Provides chronological audit views over immutable movements and commands."""

    def __init__(self, session: AsyncSession) -> None:
        self.inventory_service = InventoryService(session)
        self.command_service = CommandOrchestrationService(session)

    async def get_audit_timeline(
        self,
        business_id: uuid.UUID,
        *,
        limit: int = 30,
    ) -> list[HistoryEventResponse]:
        movements = await self.inventory_service.get_stock_movements(
            business_id=business_id,
            page=1,
            page_size=limit,
        )
        commands = await self.command_service.get_command_history(
            business_id=business_id,
            page=1,
            page_size=limit,
        )

        events: list[HistoryEventResponse] = [
            HistoryEventResponse(
                event_type="stock_movement",
                event_id=m.id,
                occurred_at=m.created_at,
                user_id=m.user_id,
                summary=(
                    f"{m.movement_type} {m.quantity_change} {m.unit_code or ''} "
                    f"for {m.product_name or m.product_id}"
                ).strip(),
                details={
                    "product_id": str(m.product_id),
                    "movement_type": m.movement_type.value,
                    "previous_stock": str(m.previous_stock),
                    "quantity_change": str(m.quantity_change),
                    "new_stock": str(m.new_stock),
                },
            )
            for m in movements.items
        ]
        events.extend(
            HistoryEventResponse(
                event_type="voice_command",
                event_id=c.id,
                occurred_at=c.created_at,
                user_id=c.user_id,
                summary=f"[{c.status.value}] {c.transcript or '(no transcript)'}",
                details={
                    "intent": c.intent,
                    "status": c.status.value,
                    "language": c.language,
                },
            )
            for c in commands.items
        )
        events.sort(key=lambda e: e.occurred_at, reverse=True)
        return events[:limit]
