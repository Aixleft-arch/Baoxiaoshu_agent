from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.policy.exceptions import (
    InvalidPolicyStatusError,
    PolicyNotFoundError,
    PolicyQueryError,
)
from app.modules.policy.models import Policy
from app.modules.policy.repository import PolicyRepository
from app.modules.policy.schemas import (
    PolicyListItem,
    PolicyListResponse,
    PolicyProductSummary,
)
from app.modules.product.models import Product

logger = get_logger(__name__)

ALLOWED_POLICY_STATUSES = {"pending", "active", "expired", "terminated"}


class PolicyService:
    """保单业务逻辑层"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = PolicyRepository(session)

    async def list_user_policies(
        self,
        user_id: int,
        status: str = "active",
    ) -> PolicyListResponse:
        """查询当前用户指定状态的保单列表"""

        normalized_status = (status or "active").strip().lower()
        if normalized_status not in ALLOWED_POLICY_STATUSES:
            raise InvalidPolicyStatusError()

        try:
            rows = await self.repository.list_by_user(user_id, normalized_status)
        except SQLAlchemyError as exc:
            logger.exception(
                "查询保单列表失败",
                user_id=user_id,
                status=normalized_status,
                error=str(exc),
            )
            raise PolicyQueryError() from exc

        logger.info(
            "保单列表查询成功",
            user_id=user_id,
            status=normalized_status,
            policy_count=len(rows),
        )
        return PolicyListResponse(
            items=[
                self._build_policy_item(policy, product)
                for policy, product in rows
            ]
        )

    async def get_user_policy(
        self,
        policy_id: UUID,
        user_id: int,
    ) -> PolicyListItem:
        """按保单 ID 查询当前用户的保单详情"""

        try:
            row = await self.repository.get_by_id(policy_id, user_id)
        except SQLAlchemyError as exc:
            logger.exception(
                "查询保单详情失败",
                user_id=user_id,
                policy_id=str(policy_id),
                error=str(exc),
            )
            raise PolicyQueryError() from exc

        if row is None:
            raise PolicyNotFoundError()

        policy, product = row
        logger.info(
            "保单详情查询成功",
            user_id=user_id,
            policy_id=str(policy.id),
        )
        return self._build_policy_item(policy, product)

    def _build_policy_item(self, policy: Policy, product: Product) -> PolicyListItem:
        """组装单个保单列表项"""

        return PolicyListItem(
            id=policy.id,
            user_id=policy.user_id,
            product_id=policy.product_id,
            policy_number=policy.policy_number,
            application_no=policy.application_no,
            status=policy.status,
            effective_at=policy.effective_at,
            expires_at=policy.expires_at,
            holder_name=policy.holder_name,
            insured_name=policy.insured_name,
            coverage_amount=policy.coverage_amount,
            premium_amount=policy.premium_amount,
            payment_frequency=policy.payment_frequency,
            beneficiary=policy.beneficiary,
            coverage_snapshot=policy.coverage_snapshot,
            product=PolicyProductSummary(
                id=product.id,
                name=product.name,
                category=product.category,
            ),
        )
