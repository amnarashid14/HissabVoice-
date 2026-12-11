"""Product normalization, fuzzy matching, and CRUD service."""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from difflib import SequenceMatcher
from typing import Literal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.modules.inventory.models import StockMovement
from app.modules.products.models import Product, ProductCostVersion
from app.modules.products.repository import (
    ARCHIVE_RECOVERY_DAYS,
    ProductListStatus,
    ProductRepository,
)
from app.modules.products.schemas import (
    ProductAliasCreateRequest,
    ProductAliasResponse,
    ProductCreateRequest,
    ProductResponse,
    ProductUpdateRequest,
)
from app.shared.enums import MovementType
from app.shared.schemas import PaginatedResponse
from app.shared.utilities import normalize_name


@dataclass(slots=True)
class FuzzyCandidate:
    """Candidate product returned by fuzzy/partial matching."""

    product: Product
    score: float
    matched_label: str


@dataclass(slots=True)
class ProductMatchResult:
    """Outcome of resolving a spoken/typed product name against a business catalogue."""

    status: Literal["exact", "ambiguous", "not_found"]
    product: Product | None = None
    candidates: list[Product] = field(default_factory=list)
    normalized_query: str = ""


class FuzzyProductMatcher:
    """Separate, testable fuzzy and token-level matcher for product names and aliases."""

    def __init__(self, min_similarity: float = 0.78) -> None:
        self.min_similarity = min_similarity

    def find_candidates(
        self,
        normalized_query: str,
        products: list[Product],
    ) -> list[FuzzyCandidate]:
        if not normalized_query:
            return []

        query_tokens = set(normalized_query.split())
        best_by_product: dict[uuid.UUID, FuzzyCandidate] = {}

        for product in products:
            labels = [
                product.normalized_name,
                normalize_name(product.name_ur) if product.name_ur else "",
                normalize_name(product.name_en) if product.name_en else "",
                *(a.normalized_alias for a in product.aliases),
            ]
            for label in labels:
                if not label:
                    continue
                score = self._score_pair(normalized_query, query_tokens, label)
                if score is None:
                    continue
                existing = best_by_product.get(product.id)
                if existing is None or score > existing.score:
                    best_by_product[product.id] = FuzzyCandidate(
                        product=product,
                        score=score,
                        matched_label=label,
                    )

        return sorted(best_by_product.values(), key=lambda c: c.score, reverse=True)

    def _score_pair(
        self,
        normalized_query: str,
        query_tokens: set[str],
        label: str,
    ) -> float | None:
        if normalized_query == label:
            return 1.0

        label_tokens = set(label.split())
        # Whole-token overlap (e.g., query="oil" matches "cooking oil" and "mustard oil")
        if query_tokens and (query_tokens <= label_tokens or label_tokens <= query_tokens):
            overlap = len(query_tokens & label_tokens) / max(len(query_tokens), len(label_tokens))
            return max(0.85, overlap)

        # Substring containment for non-trivial queries
        if len(normalized_query) >= 3 and (
            normalized_query in label or label in normalized_query
        ):
            return 0.82

        ratio = SequenceMatcher(None, normalized_query, label).ratio()
        if ratio >= self.min_similarity:
            return ratio
        return None


class ProductService:
    """Business-scoped product management and matching service."""

    def __init__(
        self,
        session: AsyncSession,
        fuzzy_matcher: FuzzyProductMatcher | None = None,
    ) -> None:
        self.session = session
        self.repo = ProductRepository(session)
        self.fuzzy_matcher = fuzzy_matcher or FuzzyProductMatcher()

    @staticmethod
    def normalize_product_name(name: str) -> str:
        return normalize_name(name)

    async def create_product(
        self,
        business_id: uuid.UUID,
        payload: ProductCreateRequest,
        *,
        user_id: uuid.UUID | None = None,
        voice_command_id: uuid.UUID | None = None,
        commit: bool = True,
    ) -> ProductResponse:
        if payload.sku:
            existing_sku = await self.repo.get_by_sku(
                business_id=business_id,
                sku=payload.sku,
            )
            if existing_sku is not None:
                raise ConflictError(
                    message=f"SKU '{payload.sku}' already exists in this business.",
                    code="DUPLICATE_SKU",
                )

        normalized_name = self.normalize_product_name(payload.name)

        try:
            product = await self.repo.create_product(
                business_id=business_id,
                name=payload.name,
                name_ur=payload.name_ur or payload.name,
                name_en=payload.name_en or payload.name,
                normalized_name=normalized_name,
                category=payload.category,
                sku=payload.sku,
                description=payload.description,
                unit_code=payload.unit_code.value,
                current_stock=payload.initial_stock,
                low_stock_threshold=payload.low_stock_threshold,
                purchase_price=payload.purchase_price,
                selling_price=payload.selling_price,
            )

            seen_aliases: set[str] = set()
            for raw_alias in payload.aliases:
                cleaned_alias = raw_alias.strip()
                if not cleaned_alias:
                    continue
                norm_alias = self.normalize_product_name(cleaned_alias)
                if norm_alias in seen_aliases:
                    continue
                seen_aliases.add(norm_alias)
                if not await self._alias_available(business_id, norm_alias):
                    raise ConflictError(
                        message=f"Alias '{cleaned_alias}' already exists in this business.",
                        code="DUPLICATE_ALIAS",
                    )
                await self.repo.create_alias(
                    business_id=business_id,
                    product_id=product.id,
                    alias=cleaned_alias,
                    normalized_alias=norm_alias,
                )

            if payload.initial_stock > Decimal("0"):
                self.session.add(
                    ProductCostVersion(
                        business_id=business_id,
                        product_id=product.id,
                        version_number=1,
                        unit_cost=payload.purchase_price,
                        quantity_received=payload.initial_stock,
                        quantity_remaining=payload.initial_stock,
                        received_by=user_id,
                    )
                )
            if payload.initial_stock > Decimal("0") and user_id is not None:
                self.session.add(
                    StockMovement(
                        business_id=business_id,
                        product_id=product.id,
                        user_id=user_id,
                        voice_command_id=voice_command_id,
                        movement_type=MovementType.OPENING_BALANCE.value,
                        quantity_change=payload.initial_stock,
                        previous_stock=Decimal("0"),
                        new_stock=payload.initial_stock,
                        reason="opening_balance",
                        reason_code="opening_balance",
                    )
                )

            if commit:
                await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                message="Product conflicts with existing SKU or alias in this business.",
                code="PRODUCT_CONFLICT",
            ) from exc

        loaded = await self.repo.get_by_id(business_id=business_id, product_id=product.id)
        assert loaded is not None
        return ProductResponse.model_validate(loaded)

    async def get_product(
        self,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
    ) -> ProductResponse:
        product = await self.repo.get_by_id(business_id=business_id, product_id=product_id)
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")
        return ProductResponse.model_validate(product)

    async def _alias_available(self, business_id: uuid.UUID, normalized_alias: str) -> bool:
        """True if the alias is free. An alias held by a product that has left the live
        catalogue (archived over 30 days ago) is released for reuse; sales keep their own
        name snapshots, so history stays readable."""
        existing = await self.repo.get_alias_by_normalized(
            business_id=business_id,
            normalized_alias=normalized_alias,
        )
        if existing is None:
            return True
        owner = await self.repo.get_by_id(business_id=business_id, product_id=existing.product_id)
        if (
            owner is not None
            and not owner.is_active
            and owner.archived_at is not None
            and datetime.now(UTC) - owner.archived_at > timedelta(days=ARCHIVE_RECOVERY_DAYS)
        ):
            await self.session.delete(existing)
            await self.session.flush()
            return True
        return False

    async def search_products(
        self,
        business_id: uuid.UUID,
        *,
        search: str | None = None,
        category: str | None = None,
        include_inactive: bool = False,
        status: ProductListStatus | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[ProductResponse]:
        items, total = await self.repo.list_products(
            business_id=business_id,
            search=search,
            category=category,
            include_inactive=include_inactive,
            status=status,
            page=page,
            page_size=page_size,
        )
        return PaginatedResponse[ProductResponse](
            items=[ProductResponse.model_validate(item) for item in items],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def update_product(
        self,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
        payload: ProductUpdateRequest,
        *,
        commit: bool = True,
    ) -> ProductResponse:
        product = await self.repo.get_by_id(business_id=business_id, product_id=product_id)
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")

        updates = payload.model_dump(exclude_unset=True)
        if "sku" in updates and updates["sku"] and updates["sku"] != product.sku:
            existing_sku = await self.repo.get_by_sku(
                business_id=business_id,
                sku=updates["sku"],
            )
            if existing_sku is not None and existing_sku.id != product.id:
                raise ConflictError(
                    message=f"SKU '{updates['sku']}' already exists in this business.",
                    code="DUPLICATE_SKU",
                )

        if "name" in updates and updates["name"] is not None:
            product.name = updates["name"]
            product.normalized_name = self.normalize_product_name(updates["name"])
            # Legacy single-name updates intentionally keep both labels in sync.
            updates.setdefault("name_ur", updates["name"])
            updates.setdefault("name_en", updates["name"])
            updates.pop("name")

        if "name_en" in updates and updates["name_en"] is not None:
            product.name = updates["name_en"]
            product.normalized_name = self.normalize_product_name(updates["name_en"])

        if "unit_code" in updates and updates["unit_code"] is not None:
            product.unit_code = updates.pop("unit_code").value

        for field_name, value in updates.items():
            setattr(product, field_name, value)

        try:
            if commit:
                await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(
                message="Product update conflicts with an existing record.",
                code="PRODUCT_CONFLICT",
            ) from exc

        loaded = await self.repo.get_by_id(business_id=business_id, product_id=product.id)
        assert loaded is not None
        return ProductResponse.model_validate(loaded)

    async def deactivate_product(
        self,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
    ) -> ProductResponse:
        product = await self.repo.get_by_id_for_update(
            business_id=business_id,
            product_id=product_id,
        )
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")
        if product.current_stock != Decimal("0"):
            raise ConflictError(
                message="A product can only be removed when its stock is zero.",
                code="PRODUCT_STOCK_NOT_ZERO",
                details={"current_stock": str(product.current_stock)},
            )
        product.is_active = False
        product.archived_at = datetime.now(UTC)
        await self.session.commit()
        loaded = await self.repo.get_by_id(business_id=business_id, product_id=product.id)
        assert loaded is not None
        return ProductResponse.model_validate(loaded)

    async def create_alias(
        self,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
        payload: ProductAliasCreateRequest,
    ) -> ProductAliasResponse:
        product = await self.repo.get_by_id(business_id=business_id, product_id=product_id)
        if product is None:
            raise NotFoundError(message="Product not found.", code="PRODUCT_NOT_FOUND")

        normalized_alias = self.normalize_product_name(payload.alias)
        if not await self._alias_available(business_id, normalized_alias):
            raise ConflictError(
                message="This alias already exists for a product in your business.",
                code="DUPLICATE_ALIAS",
            )

        alias = await self.repo.create_alias(
            business_id=business_id,
            product_id=product_id,
            alias=payload.alias,
            normalized_alias=normalized_alias,
            language=payload.language,
        )
        await self.session.commit()
        return ProductAliasResponse.model_validate(alias)

    async def match_product(
        self,
        business_id: uuid.UUID,
        query: str,
        *,
        include_inactive: bool = False,
    ) -> ProductMatchResult:
        normalized_query = self.normalize_product_name(query)
        if not normalized_query:
            return ProductMatchResult(status="not_found", normalized_query="")

        exact_matches = await self.repo.find_exact_matches(
            business_id=business_id,
            normalized_query=normalized_query,
            include_inactive=include_inactive,
        )
        if len(exact_matches) == 1:
            return ProductMatchResult(
                status="exact",
                product=exact_matches[0],
                candidates=exact_matches,
                normalized_query=normalized_query,
            )
        if len(exact_matches) > 1:
            return ProductMatchResult(
                status="ambiguous",
                candidates=exact_matches,
                normalized_query=normalized_query,
            )

        all_products = await self.repo.list_all_for_matching(
            business_id=business_id,
            include_inactive=include_inactive,
        )
        exact_bilingual = [
            product
            for product in all_products
            if normalized_query in {
                normalize_name(product.name_ur) if product.name_ur else "",
                normalize_name(product.name_en) if product.name_en else "",
            }
        ]
        if len(exact_bilingual) == 1:
            return ProductMatchResult(
                status="exact",
                product=exact_bilingual[0],
                candidates=exact_bilingual,
                normalized_query=normalized_query,
            )
        if len(exact_bilingual) > 1:
            return ProductMatchResult(
                status="ambiguous",
                candidates=exact_bilingual,
                normalized_query=normalized_query,
            )
        fuzzy_candidates = self.fuzzy_matcher.find_candidates(normalized_query, all_products)
        if fuzzy_candidates:
            return ProductMatchResult(
                status="ambiguous",
                candidates=[c.product for c in fuzzy_candidates],
                normalized_query=normalized_query,
            )

        return ProductMatchResult(status="not_found", normalized_query=normalized_query)
