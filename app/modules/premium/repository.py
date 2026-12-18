from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.premium.models import (
    InsurerApiAdapter,
    PremiumQuote,
    ProductPricingBinding,
)
from app.modules.product.models import PremiumCalcTemplate


class PremiumRepository:
    """保费试算数据访问层"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def query_active_binding(
        self,
        product_id: int,
        scenario: str,
    ) -> ProductPricingBinding | None:
        """查询产品在指定场景下生效中的试算绑定"""

        result = await self.session.execute(
            select(ProductPricingBinding)
            .join(
                PremiumCalcTemplate,
                ProductPricingBinding.pricing_schema_id == PremiumCalcTemplate.id,
            )
            .where(
                ProductPricingBinding.product_id == product_id,
                ProductPricingBinding.status == "active",
                PremiumCalcTemplate.scenario == scenario,
                PremiumCalcTemplate.status == "active",
            )
            .order_by(
                ProductPricingBinding.created_at.desc(),
                ProductPricingBinding.id.desc(),
            )
        )
        return result.scalars().first()

    async def query_schema_by_id(
        self,
        schema_id: UUID,
    ) -> PremiumCalcTemplate | None:
        """按主键查询试算模板"""

        result = await self.session.execute(
            select(PremiumCalcTemplate).where(PremiumCalcTemplate.id == schema_id)
        )
        return result.scalar_one_or_none()

    async def query_adapter_by_id(
        self,
        adapter_id: UUID,
    ) -> InsurerApiAdapter | None:
        """按主键查询保险公司试算适配器"""

        result = await self.session.execute(
            select(InsurerApiAdapter).where(InsurerApiAdapter.id == adapter_id)
        )
        return result.scalar_one_or_none()

    async def add_quote(self, quote: PremiumQuote) -> PremiumQuote:
        """新增试算报价记录"""

        self.session.add(quote)
        return quote
