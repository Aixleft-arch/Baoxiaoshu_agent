from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.policy.models import Policy
from app.modules.product.models import Product


class PolicyRepository:
    """保单模块数据访问层"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(
        self,
        policy_id: UUID,
        user_id: int,
    ) -> tuple[Policy, Product] | None:
        """按保单 ID 查询当前用户的保单，并关联产品信息"""

        result = await self.session.execute(
            select(Policy, Product)
            .join(Product, Policy.product_id == Product.id)
            .where(
                Policy.id == policy_id,
                Policy.user_id == user_id,
            )
        )
        row = result.first()
        if row is None:
            return None
        return row[0], row[1]

    async def list_by_user(
        self,
        user_id: int,
        status: str,
    ) -> list[tuple[Policy, Product]]:
        """查询用户的指定状态保单，并关联对应产品信息"""

        result = await self.session.execute(
            select(Policy, Product)
            .join(Product, Policy.product_id == Product.id)
            .where(
                Policy.user_id == user_id,
                Policy.status == status,
            )
            .order_by(
                Policy.effective_at.desc(),
                Policy.created_at.desc(),
            )
        )
        return [(policy, product) for policy, product in result.all()]
