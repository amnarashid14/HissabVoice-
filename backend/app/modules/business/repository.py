"""Database repository for businesses and business memberships."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.modules.auth.models import User
from app.modules.business.models import Business, BusinessMember


class BusinessRepository:
    """Data access layer for Business and BusinessMember models."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_business(
        self,
        *,
        name: str,
        business_type: str | None,
        description: str | None,
        country_code: str | None,
        default_currency: str | None,
        timezone: str | None,
        report_week_start: str = "monday",
    ) -> Business:
        business = Business(
            name=name,
            business_type=business_type,
            description=description,
            country_code=country_code,
            default_currency=default_currency,
            timezone=timezone,
            report_week_start=report_week_start,
            is_active=True,
        )
        self.session.add(business)
        await self.session.flush()
        return business

    async def get_business_by_id(self, business_id: uuid.UUID) -> Business | None:
        result = await self.session.execute(
            select(Business).where(Business.id == business_id, Business.is_active.is_(True))
        )
        return result.scalar_one_or_none()

    async def add_member(
        self,
        *,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        role: str,
    ) -> BusinessMember:
        member = BusinessMember(
            business_id=business_id,
            user_id=user_id,
            role=role,
            is_active=True,
        )
        self.session.add(member)
        await self.session.flush()
        return member

    async def get_membership(
        self,
        *,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> BusinessMember | None:
        result = await self.session.execute(
            select(BusinessMember)
            .options(joinedload(BusinessMember.business))
            .where(
                BusinessMember.business_id == business_id,
                BusinessMember.user_id == user_id,
                BusinessMember.is_active.is_(True),
            )
        )
        return result.scalar_one_or_none()

    async def get_any_membership(
        self,
        *,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> BusinessMember | None:
        result = await self.session.execute(
            select(BusinessMember).where(
                BusinessMember.business_id == business_id,
                BusinessMember.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_user_memberships(self, user_id: uuid.UUID) -> list[BusinessMember]:
        result = await self.session.execute(
            select(BusinessMember)
            .join(Business, Business.id == BusinessMember.business_id)
            .options(joinedload(BusinessMember.business))
            .where(
                BusinessMember.user_id == user_id,
                BusinessMember.is_active.is_(True),
                Business.is_active.is_(True),
            )
            .order_by(BusinessMember.created_at.asc())
        )
        return list(result.scalars().all())

    async def list_business_members(
        self, business_id: uuid.UUID
    ) -> list[tuple[BusinessMember, User]]:
        result = await self.session.execute(
            select(BusinessMember, User)
            .join(User, User.id == BusinessMember.user_id)
            .where(BusinessMember.business_id == business_id)
            .order_by(BusinessMember.created_at.asc())
        )
        return list(result.all())
