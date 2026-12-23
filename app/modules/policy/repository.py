from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.policy.models import Policy
from app.modules.product.models import Product


class PolicyRepository:
    """保单模块数据访问层"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, policy: Policy) -> Policy:
        """新增保单记录"""

        self.session.add(policy)
        return policy

    async def get_by_plan_item_id(
        self,
        user_id: int,
        plan_item_id: UUID,
    ) -> Policy | None:
        """按方案项 ID 查询已生成的保单，用于投保幂等判断"""

        result = await self.session.execute(
            select(Policy)
            .where(
                Policy.user_id == user_id,
                Policy.policy_snapshot["plan_item_id"].astext == str(plan_item_id),
            )
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_by_policy_number(
        self,
        policy_number: str,
        user_id: int | None = None,
    ) -> Policy | None:
        """按保单号查询保单，可选按用户过滤"""

        conditions = [func.upper(Policy.policy_number) == policy_number.strip().upper()]
        if user_id is not None:
            conditions.append(Policy.user_id == user_id)

        result = await self.session.execute(
            select(Policy).where(*conditions).limit(1)
        )
        return result.scalar_one_or_none()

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
