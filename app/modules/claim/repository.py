from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.claim.models import Claim
from app.modules.policy.models import Policy


class ClaimRepository:
    """理赔模块数据访问层"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, claim: Claim) -> Claim:
        """新增理赔记录"""

        self.session.add(claim)
        return claim

    async def get_by_claim_number(
        self,
        user_id: int,
        claim_number: str,
    ) -> tuple[Claim, Policy | None] | None:
        """按报案号查询当前用户的理赔记录，并关联保单摘要"""

        result = await self.session.execute(
            select(Claim, Policy)
            .outerjoin(Policy, Claim.policy_id == Policy.id)
            .where(
                Claim.user_id == user_id,
                func.upper(Claim.claim_number) == claim_number.strip().upper(),
            )
            .limit(1)
        )
        row = result.first()
        if row is None:
            return None
        return row[0], row[1]

    async def get_by_id(
        self,
        claim_id: UUID,
        user_id: int,
    ) -> tuple[Claim, Policy | None] | None:
        """按理赔记录 ID 查询当前用户的记录，并关联保单摘要"""

        result = await self.session.execute(
            select(Claim, Policy)
            .outerjoin(Policy, Claim.policy_id == Policy.id)
            .where(
                Claim.id == claim_id,
                Claim.user_id == user_id,
            )
        )
        row = result.first()
        if row is None:
            return None
        return row[0], row[1]

    async def list_by_user(
        self,
        user_id: int,
        policy_id: UUID | None = None,
        status: str | None = None,
    ) -> list[tuple[Claim, Policy | None]]:
        """查询用户的理赔记录，可按保单或状态筛选，并关联保单摘要"""

        conditions = [Claim.user_id == user_id]
        if policy_id is not None:
            conditions.append(Claim.policy_id == policy_id)
        if status:
            conditions.append(Claim.status == status)

        result = await self.session.execute(
            select(Claim, Policy)
            .outerjoin(Policy, Claim.policy_id == Policy.id)
            .where(*conditions)
            .order_by(
                Claim.updated_at.desc(),
                Claim.submitted_at.desc(),
            )
        )
        return [(claim, policy) for claim, policy in result.all()]
