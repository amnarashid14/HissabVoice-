"""Shared FastAPI dependencies for authentication and business authorization."""

import uuid
from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, UnauthorizedError
from app.database.connection import get_db_session
from app.modules.auth.models import User
from app.modules.auth.service import AuthService
from app.modules.business.service import BusinessContext, BusinessService
from app.shared.enums import BusinessRole

_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    session: AsyncSession = Depends(get_db_session),
) -> User:
    """Validate Bearer JWT token and load the authenticated active user."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError(
            message="Bearer authentication credentials are required.",
            code="AUTHENTICATION_REQUIRED",
        )
    auth_service = AuthService(session)
    return await auth_service.get_current_user(credentials.credentials)


async def get_current_business_context(
    x_business_id: str | None = Header(default=None, alias="X-Business-Id"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> BusinessContext:
    """Resolve and authorize the active business context for the current user."""
    parsed_business_id: uuid.UUID | None = None
    if x_business_id is not None and x_business_id.strip():
        try:
            parsed_business_id = uuid.UUID(x_business_id.strip())
        except ValueError as exc:
            raise BadRequestError(
                message="Invalid X-Business-Id header format; expected UUID.",
                code="INVALID_BUSINESS_ID",
            ) from exc

    business_service = BusinessService(session)
    return await business_service.validate_membership(
        user=current_user,
        business_id=parsed_business_id,
    )


def require_business_roles(
    *roles: BusinessRole,
) -> Callable[..., Coroutine[Any, Any, BusinessContext]]:
    """Dependency factory enforcing one of the specified roles in the current business."""

    async def _check_roles(
        context: BusinessContext = Depends(get_current_business_context),
    ) -> BusinessContext:
        BusinessService.validate_role(context.membership, roles)
        return context

    return _check_roles


def get_response_language(
    x_response_language: str = Header(default="ur", alias="X-Response-Language"),
) -> str:
    """Read the vendor's selected interface language for command clarifications."""
    value = x_response_language.strip().lower()
    return value if value in {"ur", "en", "ro"} else "ur"
