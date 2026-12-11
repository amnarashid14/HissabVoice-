"""HTTP routes for product and alias management."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    get_current_business_context,
    get_current_user,
    get_response_language,
    require_business_roles,
)
from app.database.connection import get_db_session
from app.modules.auth.models import User
from app.modules.business.service import BusinessContext
from app.modules.commands.schemas import CommandResponse
from app.modules.commands.service import CommandOrchestrationService
from app.modules.products.repository import ProductListStatus
from app.modules.products.schemas import (
    ProductAliasCreateRequest,
    ProductAliasResponse,
    ProductCreateRequest,
    ProductResponse,
    ProductUpdateRequest,
)
from app.modules.products.service import ProductService
from app.shared.enums import BusinessRole
from app.shared.schemas import PaginatedResponse

router = APIRouter(prefix="/products", tags=["products"])


@router.post("/preview", response_model=CommandResponse, status_code=status.HTTP_202_ACCEPTED)
async def preview_product(
    payload: ProductCreateRequest,
    response_language: str = Depends(get_response_language),
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(
        require_business_roles(BusinessRole.OWNER, BusinessRole.MANAGER)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    return await CommandOrchestrationService(session).prepare_product_preview(
        context=context,
        user_id=current_user.id,
        payload=payload,
        response_language=response_language,
    )


@router.post(
    "",
    response_model=CommandResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Create a new product in the current business",
)
async def create_product(
    payload: ProductCreateRequest,
    response_language: str = Depends(get_response_language),
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(
        require_business_roles(BusinessRole.OWNER, BusinessRole.MANAGER)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    return await CommandOrchestrationService(session).prepare_product_preview(
        context=context,
        user_id=current_user.id,
        payload=payload,
        response_language=response_language,
    )


@router.get(
    "",
    response_model=PaginatedResponse[ProductResponse],
    summary="List and search products in the current business",
)
async def list_products(
    search: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=100),
    include_inactive: bool = Query(default=False),
    status: ProductListStatus | None = Query(
        default=None,
        description=(
            "all = live catalogue incl. archived in the 30-day window; active; low_out; "
            "archived; removed = archived over 30 days ago (history only)."
        ),
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedResponse[ProductResponse]:
    service = ProductService(session)
    return await service.search_products(
        context.business.id,
        search=search,
        category=category,
        include_inactive=include_inactive,
        status=status,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{product_id}",
    response_model=ProductResponse,
    summary="Get a product by ID within the current business",
)
async def get_product(
    product_id: uuid.UUID,
    context: BusinessContext = Depends(get_current_business_context),
    session: AsyncSession = Depends(get_db_session),
) -> ProductResponse:
    service = ProductService(session)
    return await service.get_product(context.business.id, product_id)


@router.patch(
    "/{product_id}",
    response_model=CommandResponse,
    summary="Update a product in the current business",
)
async def update_product(
    product_id: uuid.UUID,
    payload: ProductUpdateRequest,
    response_language: str = Depends(get_response_language),
    context: BusinessContext = Depends(
        require_business_roles(BusinessRole.OWNER, BusinessRole.MANAGER)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    return await CommandOrchestrationService(session).prepare_product_update_preview(
        context=context,
        user_id=context.membership.user_id,
        product_id=product_id,
        payload=payload,
        response_language=response_language,
    )


@router.post("/{product_id}/preview", response_model=CommandResponse)
async def preview_product_update(
    product_id: uuid.UUID,
    payload: ProductUpdateRequest,
    response_language: str = Depends(get_response_language),
    current_user: User = Depends(get_current_user),
    context: BusinessContext = Depends(
        require_business_roles(BusinessRole.OWNER, BusinessRole.MANAGER)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> CommandResponse:
    return await CommandOrchestrationService(session).prepare_product_update_preview(
        context=context,
        user_id=current_user.id,
        product_id=product_id,
        payload=payload,
        response_language=response_language,
    )


@router.delete(
    "/{product_id}",
    response_model=ProductResponse,
    summary="Soft-deactivate a product instead of deleting historical records",
)
async def deactivate_product(
    product_id: uuid.UUID,
    context: BusinessContext = Depends(
        require_business_roles(BusinessRole.OWNER)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ProductResponse:
    service = ProductService(session)
    return await service.deactivate_product(context.business.id, product_id)


@router.post(
    "/{product_id}/aliases",
    response_model=ProductAliasResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add an alternative voice/text alias to a product",
)
async def create_product_alias(
    product_id: uuid.UUID,
    payload: ProductAliasCreateRequest,
    context: BusinessContext = Depends(
        require_business_roles(BusinessRole.OWNER, BusinessRole.MANAGER)
    ),
    session: AsyncSession = Depends(get_db_session),
) -> ProductAliasResponse:
    service = ProductService(session)
    return await service.create_alias(context.business.id, product_id, payload)
