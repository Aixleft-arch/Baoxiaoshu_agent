from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.policy.models import Policy
from app.modules.product.models import Product


class ClaimGuideRepository:
    """理赔指南数据访问层"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_policy_with_product(
        self,
        policy_id: UUID,
    ) -> tuple[Policy, Product] | None:
        """按保单 ID 查询保单及其对应产品"""

        result = await self.session.execute(
            select(Policy, Product)
            .join(Product, Policy.product_id == Product.id)
            .where(Policy.id == policy_id)
        )
        row = result.first()
        if row is None:
            return None
        return row[0], row[1]
