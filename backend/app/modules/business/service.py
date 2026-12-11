"""Business management service and RBAC validation."""

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.modules.auth.models import User
from app.modules.auth.repository import AuthRepository
from app.modules.business.models import Business, BusinessMember
from app.modules.business.repository import BusinessRepository
from app.modules.business.schemas import (
    AddMemberRequest,
    BusinessCreateRequest,
    BusinessMemberResponse,
    BusinessMembershipResponse,
    BusinessResponse,
    BusinessUpdateRequest,
)
from app.shared.enums import BusinessRole


@dataclass(slots=True)
class BusinessContext:
    """Authenticated business context resolved from membership."""

    business: Business
    membership: BusinessMember

    @property
    def role(self) -> BusinessRole:
        return BusinessRole(self.membership.role)


class BusinessService:
    """Business operations, membership management, and authorization checks."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = BusinessRepository(session)
        self.auth_repo = AuthRepository(session)

    async def create_business(
        self,
        user: User,
        payload: BusinessCreateRequest,
    ) -> BusinessMembershipResponse:
        business = await self.repo.create_business(
            name=payload.name,
            business_type=payload.business_type,
            description=payload.description,
            country_code=payload.country_code,
            default_currency=payload.default_currency,
            timezone=payload.timezone,
            report_week_start=payload.report_week_start,
        )
        membership = await self.repo.add_member(
            business_id=business.id,
            user_id=user.id,
            role=BusinessRole.OWNER.value,
        )
        await self.session.commit()
        await self.session.refresh(business)
        return BusinessMembershipResponse(
            business=BusinessResponse.model_validate(business),
            role=BusinessRole(membership.role),
        )

    async def get_user_businesses(self, user: User) -> list[BusinessMembershipResponse]:
        memberships = await self.repo.list_user_memberships(user.id)
        return [
            BusinessMembershipResponse(
                business=BusinessResponse.model_validate(m.business),
                role=BusinessRole(m.role),
            )
            for m in memberships
        ]

    async def validate_membership(
        self,
        *,
        user: User,
        business_id: uuid.UUID | None,
    ) -> BusinessContext:
        if business_id is not None:
            membership = await self.repo.get_membership(
                business_id=business_id,
                user_id=user.id,
            )
            if membership is None or not membership.business.is_active:
                raise ForbiddenError(
                    message="You do not have access to this business.",
                    code="BUSINESS_ACCESS_DENIED",
                )
            return BusinessContext(business=membership.business, membership=membership)

        memberships = await self.repo.list_user_memberships(user.id)
        if len(memberships) == 0:
            raise BadRequestError(
                message="You do not belong to any active business. Create a business first.",
                code="NO_ACTIVE_BUSINESS",
            )
        if len(memberships) > 1:
            raise BadRequestError(
                message="Multiple businesses found. Provide the X-Business-Id header.",
                code="BUSINESS_CONTEXT_REQUIRED",
            )
        only = memberships[0]
        return BusinessContext(business=only.business, membership=only)

    @staticmethod
    def validate_role(
        membership: BusinessMember,
        allowed_roles: tuple[BusinessRole, ...] | list[BusinessRole],
    ) -> None:
        role = BusinessRole(membership.role)
        if role not in allowed_roles:
            raise ForbiddenError(
                message="Insufficient role permissions for this operation.",
                code="INSUFFICIENT_ROLE",
                details={
                    "required_roles": [r.value for r in allowed_roles],
                    "current_role": role.value,
                },
            )

    async def update_business(
        self,
        context: BusinessContext,
        payload: BusinessUpdateRequest,
    ) -> BusinessResponse:
        self.validate_role(context.membership, (BusinessRole.OWNER, BusinessRole.MANAGER))
        updates = payload.model_dump(exclude_unset=True)
        for field, value in updates.items():
            setattr(context.business, field, value)
        await self.session.commit()
        await self.session.refresh(context.business)
        return BusinessResponse.model_validate(context.business)

    async def get_members(self, context: BusinessContext) -> list[BusinessMemberResponse]:
        rows = await self.repo.list_business_members(context.business.id)
        return [
            BusinessMemberResponse(
                id=member.id,
                business_id=member.business_id,
                user_id=user.id,
                full_name=user.full_name,
                email=user.email,
                phone=user.phone,
                role=BusinessRole(member.role),
                is_active=member.is_active,
                created_at=member.created_at,
            )
            for member, user in rows
        ]

    async def add_member(
        self,
        context: BusinessContext,
        payload: AddMemberRequest,
    ) -> BusinessMemberResponse:
        self.validate_role(context.membership, (BusinessRole.OWNER, BusinessRole.MANAGER))
        if context.role == BusinessRole.MANAGER and payload.role != BusinessRole.STAFF:
            raise ForbiddenError(
                message="Managers can only add staff members.",
                code="INSUFFICIENT_ROLE",
            )

        target_user: User | None = None
        if payload.user_id:
            target_user = await self.auth_repo.get_user_by_id(payload.user_id)
        elif payload.email:
            target_user = await self.auth_repo.get_user_by_email(payload.email)
        elif payload.phone:
            target_user = await self.auth_repo.get_user_by_phone(payload.phone)

        if target_user is None or not target_user.is_active:
            raise NotFoundError(
                message="Target user account not found.",
                code="USER_NOT_FOUND",
            )

        existing = await self.repo.get_any_membership(
            business_id=context.business.id,
            user_id=target_user.id,
        )
        if existing is not None:
            raise ConflictError(
                message="User is already a member of this business.",
                code="MEMBER_ALREADY_EXISTS",
            )

        member = await self.repo.add_member(
            business_id=context.business.id,
            user_id=target_user.id,
            role=payload.role.value,
        )
        await self.session.commit()
        return BusinessMemberResponse(
            id=member.id,
            business_id=member.business_id,
            user_id=target_user.id,
            full_name=target_user.full_name,
            email=target_user.email,
            phone=target_user.phone,
            role=BusinessRole(member.role),
            is_active=member.is_active,
            created_at=member.created_at,
        )
