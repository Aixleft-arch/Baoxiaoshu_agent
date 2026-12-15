from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.product.models import Product
from app.modules.product.repository import ProductRepository


class ProductService:

    def __init__(self,session:AsyncSession):
        self.session = session
        self.repository = ProductRepository(session)

    async def list_products(self,category:str | None = None) -> list[Product]:
        return await self.repository.query_by_category(category = category)

    async def list_candidates(
        self,
        categories: list[str],
        premium_min: Decimal | None,
        limit_per_category: int | None = 5
    ) -> list[Product]:
        candidate_product : list[Product] = []

        for category in dict.fromkeys(categories):
            products = await self.repository.query_limited_by_category(
            category = category,
            premium_min=premium_min,
            limit=limit_per_category)

            candidate_product.extend(products)

        return candidate_product

