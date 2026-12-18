from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession
from app.core.logging import get_logger
from app.modules.product.exceptions import PricingSchemaNotFoundError
from app.modules.product.models import PremiumCalcTemplate, Product
from app.modules.product.repository import ProductRepository

logger = get_logger(__name__)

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

    async def get_product(self,product_id:int) -> Product | None:
        return await self.repository.query_by_id(product_id)


    async def get_active_premium_calc_template(self,product_id:int) -> PremiumCalcTemplate:
        try:
            return await self.repository.query_active_premium_calc_template_by_product(product_id)
        except PricingSchemaNotFoundError:
            logger.info(f"Product {product_id} 没有生效的保费试算字段和规则模板")
            raise
           
