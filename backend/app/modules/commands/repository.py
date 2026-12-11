"""Database repository for VoiceCommand records."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.commands.models import VoiceCommand


class CommandRepository:
    """Business-scoped data access layer for voice and text commands."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_command(
        self,
        *,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        status: str,
        transcript: str | None = None,
        language: str | None = None,
        response_language: str = "ur",
    ) -> VoiceCommand:
        cmd = VoiceCommand(
            business_id=business_id,
            user_id=user_id,
            status=status,
            transcript=transcript,
            language=language,
            response_language=response_language,
        )
        self.session.add(cmd)
        await self.session.flush()
        return cmd

    async def get_by_id(
        self,
        *,
        business_id: uuid.UUID,
        command_id: uuid.UUID,
    ) -> VoiceCommand | None:
        result = await self.session.execute(
            select(VoiceCommand).where(
                VoiceCommand.business_id == business_id,
                VoiceCommand.id == command_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_id_for_update(
        self,
        *,
        business_id: uuid.UUID,
        command_id: uuid.UUID,
    ) -> VoiceCommand | None:
        result = await self.session.execute(
            select(VoiceCommand)
            .where(
                VoiceCommand.business_id == business_id,
                VoiceCommand.id == command_id,
            )
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def list_history(
        self,
        *,
        business_id: uuid.UUID,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[VoiceCommand], int]:
        filters = [VoiceCommand.business_id == business_id]
        if status is not None:
            filters.append(VoiceCommand.status == status)

        total = int(
            (
                await self.session.execute(
                    select(func.count(VoiceCommand.id)).where(*filters)
                )
            ).scalar_one()
        )

        stmt = (
            select(VoiceCommand)
            .where(*filters)
            .order_by(VoiceCommand.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total
