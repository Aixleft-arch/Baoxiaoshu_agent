from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.insurance_plan.models import InsurancePlan, InsurancePlanItem


class InsurancePlanRepository:
    """保险推荐方案数据访问层"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, plan: InsurancePlan) -> InsurancePlan:
        """新增方案主记录"""

        self.session.add(plan)
        return plan

    async def add_items(self, items: list[InsurancePlanItem]) -> None:
        """批量新增方案产品项"""

        self.session.add_all(items)

    async def get_by_id(
        self,
        plan_id: UUID,
        *,
        user_id: int | None = None,
    ) -> InsurancePlan | None:
        """按主键查询方案，可选按用户过滤"""

        conditions = [InsurancePlan.id == plan_id]
        if user_id is not None:
            conditions.append(InsurancePlan.user_id == user_id)

        result = await self.session.execute(
            select(InsurancePlan).where(*conditions)
        )
        return result.scalar_one_or_none()

    async def list_by_user(
        self,
        user_id: int,
        status: str | None = None,
    ) -> list[InsurancePlan]:
        """查询用户保存的方案列表"""

        conditions = [InsurancePlan.user_id == user_id]
        if status:
            conditions.append(InsurancePlan.status == status)

        result = await self.session.execute(
            select(InsurancePlan)
            .where(*conditions)
            .order_by(
                InsurancePlan.created_at.desc(),
                InsurancePlan.id.desc(),
            )
        )
        return list(result.scalars().all())

    async def get_current_by_user(self, user_id: int) -> InsurancePlan | None:
        """查询用户最新的保险方案"""

        result = await self.session.execute(
            select(InsurancePlan)
            .where(InsurancePlan.user_id == user_id)
            .order_by(
                InsurancePlan.created_at.desc(),
                InsurancePlan.id.desc(),
            )
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def list_items(self, plan_id: UUID) -> list[InsurancePlanItem]:
        """查询方案下的全部产品项"""

        result = await self.session.execute(
            select(InsurancePlanItem)
            .where(InsurancePlanItem.plan_id == plan_id)
            .order_by(
                InsurancePlanItem.priority.asc(),
                InsurancePlanItem.created_at.asc(),
                InsurancePlanItem.id.asc(),
            )
        )
        return list(result.scalars().all())

    async def get_item_by_id(
        self,
        plan_id: UUID,
        item_id: UUID,
    ) -> InsurancePlanItem | None:
        """按主键查询方案下的产品项"""

        result = await self.session.execute(
            select(InsurancePlanItem).where(
                InsurancePlanItem.id == item_id,
                InsurancePlanItem.plan_id == plan_id,
            )
        )
        return result.scalar_one_or_none()

    async def delete_items_by_plan_id(self, plan_id: UUID) -> None:
        """删除方案下的全部产品项"""

        await self.session.execute(
            delete(InsurancePlanItem).where(InsurancePlanItem.plan_id == plan_id)
        )

    async def list_items_by_plan_ids(
        self,
        plan_ids: list[UUID],
    ) -> list[InsurancePlanItem]:
        """批量查询多个方案下的产品项"""

        if not plan_ids:
            return []

        result = await self.session.execute(
            select(InsurancePlanItem)
            .where(InsurancePlanItem.plan_id.in_(plan_ids))
            .order_by(
                InsurancePlanItem.plan_id.asc(),
                InsurancePlanItem.priority.asc(),
                InsurancePlanItem.created_at.asc(),
                InsurancePlanItem.id.asc(),
            )
        )
        return list(result.scalars().all())

    async def update_status(
        self,
        plan_id: UUID,
        user_id: int,
        status: str,
    ) -> InsurancePlan | None:
        """更新方案状态"""

        plan = await self.get_by_id(plan_id, user_id=user_id)
        if plan is None:
            return None
        plan.status = status
        return plan

    async def delete(self, plan: InsurancePlan) -> None:
        """删除方案（数据库外键会级联删除产品项）"""

        await self.session.delete(plan)
