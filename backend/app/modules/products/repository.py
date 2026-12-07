"""Database repository for products and product aliases."""

import uuid
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.products.models import Product, ProductAlias


class ProductRepository:
    """Business-scoped data access layer for Product and ProductAlias."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_product(
        self,
        *,
        business_id: uuid.UUID,
        name: str,
        normalized_name: str,
        category: str | None,
        sku: str | None,
        description: str | None,
        unit_code: str,
        current_stock: Decimal,
        low_stock_threshold: Decimal | None,
        purchase_price: Decimal | None,
        selling_price: Decimal | None,
    ) -> Product:
        product = Product(
            business_id=business_id,
            name=name,
            normalized_name=normalized_name,
            category=category,
            sku=sku,
            description=description,
            unit_code=unit_code,
            current_stock=current_stock,
            low_stock_threshold=low_stock_threshold,
            purchase_price=purchase_price,
            selling_price=selling_price,
            is_active=True,
        )
        self.session.add(product)
        await self.session.flush()
        return product

    async def get_by_id(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
    ) -> Product | None:
        result = await self.session.execute(
            select(Product)
            .options(selectinload(Product.aliases))
            .where(Product.business_id == business_id, Product.id == product_id)
        )
        return result.scalar_one_or_none()

    async def get_by_id_for_update(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
    ) -> Product | None:
        result = await self.session.execute(
            select(Product)
            .where(Product.business_id == business_id, Product.id == product_id)
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def get_by_sku(
        self,
        *,
        business_id: uuid.UUID,
        sku: str,
    ) -> Product | None:
        result = await self.session.execute(
            select(Product).where(Product.business_id == business_id, Product.sku == sku)
        )
        return result.scalar_one_or_none()

    async def list_products(
        self,
        *,
        business_id: uuid.UUID,
        search: str | None = None,
        category: str | None = None,
        include_inactive: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Product], int]:
        filters = [Product.business_id == business_id]
        if not include_inactive:
            filters.append(Product.is_active.is_(True))
        if category:
            filters.append(Product.category == category)
        if search:
            pattern = f"%{search.strip()}%"
            alias_match = select(ProductAlias.product_id).where(
                ProductAlias.business_id == business_id,
                ProductAlias.alias.ilike(pattern),
            )
            filters.append(
                or_(
                    Product.name.ilike(pattern),
                    Product.sku.ilike(pattern),
                    Product.id.in_(alias_match),
                )
            )

        count_stmt = select(func.count(Product.id)).where(*filters)
        total = int((await self.session.execute(count_stmt)).scalar_one())

        stmt = (
            select(Product)
            .options(selectinload(Product.aliases))
            .where(*filters)
            .order_by(Product.name.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def create_alias(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
        alias: str,
        normalized_alias: str,
        language: str | None = None,
    ) -> ProductAlias:
        record = ProductAlias(
            business_id=business_id,
            product_id=product_id,
            alias=alias,
            normalized_alias=normalized_alias,
            language=language,
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def get_alias_by_normalized(
        self,
        *,
        business_id: uuid.UUID,
        normalized_alias: str,
    ) -> ProductAlias | None:
        result = await self.session.execute(
            select(ProductAlias).where(
                ProductAlias.business_id == business_id,
                ProductAlias.normalized_alias == normalized_alias,
            )
        )
        return result.scalar_one_or_none()

    async def find_exact_matches(
        self,
        *,
        business_id: uuid.UUID,
        normalized_query: str,
        include_inactive: bool = False,
    ) -> list[Product]:
        """Find active products matching normalized_name or normalized_alias exactly."""
        active_filter = [] if include_inactive else [Product.is_active.is_(True)]

        by_name_stmt = select(Product).where(
            Product.business_id == business_id,
            Product.normalized_name == normalized_query,
            *active_filter,
        )
        by_alias_stmt = (
            select(Product)
            .join(ProductAlias, ProductAlias.product_id == Product.id)
            .where(
                Product.business_id == business_id,
                ProductAlias.business_id == business_id,
                ProductAlias.normalized_alias == normalized_query,
                *active_filter,
            )
        )

        name_matches = list((await self.session.execute(by_name_stmt)).scalars().all())
        alias_matches = list((await self.session.execute(by_alias_stmt)).scalars().all())

        seen: dict[uuid.UUID, Product] = {}
        for prod in [*name_matches, *alias_matches]:
            seen[prod.id] = prod
        return list(seen.values())

    async def list_all_for_matching(
        self,
        *,
        business_id: uuid.UUID,
        include_inactive: bool = False,
    ) -> list[Product]:
        filters = [Product.business_id == business_id]
        if not include_inactive:
            filters.append(Product.is_active.is_(True))
        result = await self.session.execute(
            select(Product)
            .options(selectinload(Product.aliases))
            .where(*filters)
            .order_by(Product.name.asc())
        )
        return list(result.scalars().all())
