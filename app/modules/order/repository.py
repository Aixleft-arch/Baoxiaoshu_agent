from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.order.models import Order
from app.modules.premium.models import PremiumQuote


class OrderRepository:
    """订单模块数据访问层"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_by_user(self, user_id: int) -> list[Order]:
        """查询用户创建的全部投保订单"""

        result = await self.session.execute(
            select(Order)
            .where(Order.user_id == user_id)
            .order_by(
                Order.created_at.desc(),
                Order.id.desc(),
            )
        )
        return list(result.scalars().all())

    async def get_by_id(self, order_id: UUID, user_id: int) -> Order | None:
        """按订单 ID 查询当前用户的订单"""

        result = await self.session.execute(
            select(Order).where(
                Order.id == order_id,
                Order.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_idempotency_key(self, idempotency_key: str) -> Order | None:
        """按幂等键查询订单"""

        result = await self.session.execute(
            select(Order).where(Order.idempotency_key == idempotency_key)
        )
        return result.scalar_one_or_none()

    async def list_quotes_by_ids(
        self,
        quote_ids: list[UUID],
    ) -> list[PremiumQuote]:
        """批量查询报价单"""

        if not quote_ids:
            return []

        result = await self.session.execute(
            select(PremiumQuote).where(PremiumQuote.id.in_(quote_ids))
        )
        return list(result.scalars().all())

    async def add(self, order: Order) -> Order:
        """新增订单"""

        self.session.add(order)
        return order
