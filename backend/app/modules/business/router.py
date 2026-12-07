"""Business HTTP routes."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_business_context, get_current_user
from app.database.connection import get_db_session
from app.modules.auth.models import User
from app.modules.business.schemas import (
    AddMemberRequest,
    BusinessCreateRequest,
    BusinessMemberResponse,
    BusinessMembershipResponse,
    BusinessResponse,
    BusinessUpdateRequest,
)
from app.modules.business.service import BusinessContext, BusinessService

router = APIRouter(prefix="/businesses", tags=["businesses"])


@router.post(
    "",
    response_model=BusinessMembershipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new vendor business and assign creator as owner",
)
async def create_business(
    payload: BusinessCreateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> BusinessMembershipResponse:
    service = BusinessService(session)
    return await service.create_business(current_user, payload)


@router.get(
    "",
    response_model=list[BusinessMembershipResponse],
    summary="List all active businesses the authenticated user belongs to",
)
async def list_businesses(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[BusinessMembershipResponse]:
    service = BusinessService(session)
    return await service.get_user_businesses(current_user)


@router.get(
    "/current",
    response_model=BusinessResponse,
    summary="Get the currently selected business context",
)
async def get_current_business(
    context: BusinessContext = Depends(get_current_business_context),
) -> BusinessResponse:
    return BusinessResponse.model_validate(context.business)


@router.patch(
    "/current",
    response_model=BusinessResponse,
    summary="Update the currently selected business profile",
)
async def update_current_business(
    payload: BusinessUpdateRequest,
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> BusinessResponse:
    service = BusinessService(session)
    return await service.update_business(context, payload)


@router.get(
    "/current/members",
    response_model=list[BusinessMemberResponse],
    summary="List members of the current business",
)
async def list_current_business_members(
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> list[BusinessMemberResponse]:
    service = BusinessService(session)
    return await service.get_members(context)


@router.post(
    "/current/members",
    response_model=BusinessMemberResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a user to the current business",
)
async def add_current_business_member(
    payload: AddMemberRequest,
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> BusinessMemberResponse:
    service = BusinessService(session)
    return await service.add_member(context, payload)
