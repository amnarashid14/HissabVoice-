"""Authentication service implementing registration, login, and token rotation."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_refresh_token,
    needs_password_rehash,
)
from app.core.security import (
    hash_password as argon2_hash_password,
)
from app.core.security import (
    verify_password as argon2_verify_password,
)
from app.modules.auth.models import User
from app.modules.auth.repository import AuthRepository
from app.modules.auth.schemas import (
    AuthResponse,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)


class AuthService:
    """Business logic for user authentication and rotating refresh tokens."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = AuthRepository(session)

    @staticmethod
    def hash_password(password: str) -> str:
        return argon2_hash_password(password)

    @staticmethod
    def verify_password(password: str, password_hash: str) -> bool:
        return argon2_verify_password(password, password_hash)

    async def register_user(self, payload: RegisterRequest) -> AuthResponse:
        if payload.email and await self.repo.get_user_by_email(payload.email):
            raise ConflictError(
                message="An account with this email already exists.",
                code="EMAIL_ALREADY_REGISTERED",
            )
        if payload.phone and await self.repo.get_user_by_phone(payload.phone):
            raise ConflictError(
                message="An account with this phone number already exists.",
                code="PHONE_ALREADY_REGISTERED",
            )

        try:
            user = await self.repo.create_user(
                full_name=payload.full_name,
                email=payload.email,
                phone=payload.phone,
                password_hash=self.hash_password(payload.password),
            )
            tokens = await self.issue_tokens(user.id)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                message="User account already exists.",
                code="USER_ALREADY_EXISTS",
            ) from exc

        return AuthResponse(
            user=UserResponse.model_validate(user),
            **tokens.model_dump(),
        )

    async def authenticate_user(self, payload: LoginRequest) -> AuthResponse:
        assert payload.identifier is not None
        user = await self.repo.get_user_by_identifier(payload.identifier)
        if user is None or not self.verify_password(payload.password, user.password_hash):
            raise UnauthorizedError(
                message="Invalid login credentials.",
                code="INVALID_CREDENTIALS",
            )
        if not user.is_active:
            raise UnauthorizedError(
                message="This user account is inactive.",
                code="ACCOUNT_INACTIVE",
            )

        if needs_password_rehash(user.password_hash):
            user.password_hash = self.hash_password(payload.password)

        tokens = await self.issue_tokens(user.id)
        await self.session.commit()

        return AuthResponse(
            user=UserResponse.model_validate(user),
            **tokens.model_dump(),
        )

    async def issue_tokens(self, user_id: uuid.UUID) -> TokenResponse:
        settings = get_settings()
        access_token, expires_in = create_access_token(user_id)
        raw_refresh = generate_refresh_token()
        expires_at = datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days)

        await self.repo.create_refresh_token(
            user_id=user_id,
            token_hash=hash_refresh_token(raw_refresh),
            expires_at=expires_at,
        )
        return TokenResponse(
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_in=expires_in,
        )

    async def refresh_tokens(self, raw_refresh_token: str) -> TokenResponse:
        settings = get_settings()
        token_hash = hash_refresh_token(raw_refresh_token)
        record = await self.repo.get_refresh_token_by_hash_for_update(token_hash)

        if record is None:
            raise UnauthorizedError(
                message="Invalid refresh token.",
                code="INVALID_REFRESH_TOKEN",
            )

        now = datetime.now(UTC)
        if record.revoked_at is not None:
            # Reuse of a rotated/revoked refresh token signals potential theft: revoke family
            await self.repo.revoke_all_user_refresh_tokens(record.user_id)
            await self.session.commit()
            raise UnauthorizedError(
                message="Refresh token has been revoked. Please log in again.",
                code="REFRESH_TOKEN_REUSED",
            )

        if record.expires_at <= now:
            record.revoked_at = now
            await self.session.commit()
            raise UnauthorizedError(
                message="Refresh token has expired.",
                code="REFRESH_TOKEN_EXPIRED",
            )

        user = await self.repo.get_user_by_id(record.user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError(
                message="User account is inactive or unavailable.",
                code="ACCOUNT_INACTIVE",
            )

        new_raw_refresh = generate_refresh_token()
        new_expires_at = now + timedelta(days=settings.refresh_token_expire_days)
        new_record = await self.repo.create_refresh_token(
            user_id=user.id,
            token_hash=hash_refresh_token(new_raw_refresh),
            expires_at=new_expires_at,
        )
        record.revoked_at = now
        record.replaced_by_id = new_record.id
        await self.session.commit()

        access_token, expires_in = create_access_token(user.id)
        return TokenResponse(
            access_token=access_token,
            refresh_token=new_raw_refresh,
            expires_in=expires_in,
        )

    async def get_current_user(self, bearer_token: str) -> User:
        user_id = decode_access_token(bearer_token)
        user = await self.repo.get_user_by_id(user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError(
                message="Authenticated user not found or inactive.",
                code="USER_NOT_FOUND",
            )
        return user
