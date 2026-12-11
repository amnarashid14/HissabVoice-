"""Database access for sales and FIFO cost layers."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.products.models import Product, ProductCostVersion
from app.modules.sales.models import Sale, SaleCostAllocation


class SaleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_product_for_update(
        self, *, business_id: uuid.UUID, product_id: uuid.UUID
    ) -> Product | None:
        result = await self.session.execute(
            select(Product)
            .where(Product.business_id == business_id, Product.id == product_id)
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def get_cost_versions_for_update(
        self, *, business_id: uuid.UUID, product_id: uuid.UUID
    ) -> list[ProductCostVersion]:
        result = await self.session.execute(
            select(ProductCostVersion)
            .where(
                ProductCostVersion.business_id == business_id,
                ProductCostVersion.product_id == product_id,
                ProductCostVersion.quantity_remaining > Decimal("0"),
            )
            .order_by(ProductCostVersion.version_number.asc())
            .with_for_update()
        )
        return list(result.scalars().all())

    async def create_sale(self, sale: Sale) -> Sale:
        self.session.add(sale)
        await self.session.flush()
        return sale

    async def get_recent_sales_for_correction(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
    ) -> list[Sale]:
        result = await self.session.execute(
            select(Sale)
            .where(
                Sale.business_id == business_id,
                Sale.product_id == product_id,
                Sale.quantity > Decimal("0"),
            )
            .order_by(Sale.created_at.desc(), Sale.id.desc())
            .with_for_update()
        )
        return list(result.scalars().all())

    async def get_sale_for_update(
        self,
        *,
        business_id: uuid.UUID,
        sale_id: uuid.UUID,
    ) -> Sale | None:
        result = await self.session.execute(
            select(Sale)
            .where(Sale.business_id == business_id, Sale.id == sale_id)
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def get_sale(self, *, business_id: uuid.UUID, sale_id: uuid.UUID) -> Sale | None:
        result = await self.session.execute(
            select(Sale).where(Sale.business_id == business_id, Sale.id == sale_id)
        )
        return result.scalar_one_or_none()

    async def list_recent_sales(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
        limit: int,
    ) -> list[Sale]:
        result = await self.session.execute(
            select(Sale)
            .where(
                Sale.business_id == business_id,
                Sale.product_id == product_id,
                Sale.quantity > Decimal("0"),
            )
            .order_by(Sale.created_at.desc(), Sale.id.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def sum_correctable_sales_quantity(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID,
    ) -> Decimal:
        result = await self.session.execute(
            select(func.coalesce(func.sum(Sale.quantity), 0)).where(
                Sale.business_id == business_id,
                Sale.product_id == product_id,
                Sale.quantity > Decimal("0"),
            )
        )
        return Decimal(result.scalar_one())

    async def get_sale_allocations_for_update(
        self,
        *,
        business_id: uuid.UUID,
        sale_id: uuid.UUID,
    ) -> list[tuple[SaleCostAllocation, ProductCostVersion]]:
        result = await self.session.execute(
            select(SaleCostAllocation, ProductCostVersion)
            .join(
                ProductCostVersion,
                (ProductCostVersion.business_id == SaleCostAllocation.business_id)
                & (ProductCostVersion.id == SaleCostAllocation.product_cost_version_id),
            )
            .where(
                SaleCostAllocation.business_id == business_id,
                SaleCostAllocation.sale_id == sale_id,
            )
            .order_by(SaleCostAllocation.created_at.desc(), SaleCostAllocation.id.desc())
            .with_for_update()
        )
        return list(result.all())

    async def list_sales(
        self,
        *,
        business_id: uuid.UUID,
        product_id: uuid.UUID | None,
        start_at: datetime | None,
        end_at: datetime | None,
        page: int,
        page_size: int,
    ) -> tuple[list[Sale], int]:
        filters = [Sale.business_id == business_id]
        if product_id is not None:
            filters.append(Sale.product_id == product_id)
        if start_at is not None:
            filters.append(Sale.created_at >= start_at)
        if end_at is not None:
            filters.append(Sale.created_at < end_at)

        total = int(
            await self.session.scalar(select(func.count()).select_from(Sale).where(*filters)) or 0
        )
        result = await self.session.execute(
            select(Sale)
            .where(*filters)
            .order_by(Sale.created_at.desc(), Sale.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(result.scalars().all()), total
