from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.auth.models import User
from app.modules.policy.exceptions import (
    InvalidPolicyStatusError,
    PolicyAlreadyExistsError,
    PolicyCreateError,
    PolicyNotFoundError,
    PolicyQueryError,
    PolicyValidationError,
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

    async def create_policy(
        self,
        user_id: int,
        product_id: int,
        *,
        policy_number: str | None = None,
        premium_amount: Decimal | None = None,
        coverage_amount: Decimal | None = None,
        payment_frequency: str | None = None,
    ) -> PolicyListItem:
        """为当前用户创建保单"""

        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
            raise PolicyValidationError("用户身份无效，无法创建保单")
        if isinstance(product_id, bool) or not isinstance(product_id, int) or product_id <= 0:
            raise PolicyValidationError("保险产品 ID 必须为正整数")
        if premium_amount is not None and premium_amount < 0:
            raise PolicyValidationError("保费金额不能为负数")
        if coverage_amount is not None and coverage_amount < 0:
            raise PolicyValidationError("保额不能为负数")

        normalized_number = policy_number.strip().upper() if policy_number else None
        if normalized_number == "":
            normalized_number = None
        if normalized_number and len(normalized_number) > 60:
            raise PolicyValidationError("保单号长度不能超过 60 个字符")

        try:
            product = await self.session.scalar(
                select(Product).where(Product.id == product_id)
            )
            if product is None:
                raise PolicyValidationError("保险产品不存在")
            if product.status != "active":
                raise PolicyValidationError("该保险产品当前不可投保")

            if normalized_number:
                duplicate = await self.repository.get_by_policy_number(
                    normalized_number
                )
                if duplicate is not None:
                    raise PolicyAlreadyExistsError(
                        f"保单号 {normalized_number} 已存在"
                    )

            user = await self.session.get(User, user_id)
            now = datetime.now(UTC)
            insured_name = (user.display_name or user.username) if user else None
            policy = Policy(
                id=uuid4(),
                user_id=user_id,
                product_id=product.id,
                policy_number=(
                    normalized_number
                    or f"POL-{now:%Y%m%d%H%M%S}-{uuid4().hex[:8].upper()}"
                ),
                status="active",
                effective_at=now,
                expires_at=now + timedelta(days=365),
                application_no=f"APP-{now:%Y%m%d%H%M%S}-{uuid4().hex[:8].upper()}",
                holder_name=insured_name,
                insured_name=insured_name,
                coverage_amount=coverage_amount,
                premium_amount=premium_amount,
                payment_frequency=payment_frequency,
                beneficiary=None,
                policy_snapshot={
                    "source": "agent_tool",
                    "product_id": product.id,
                    "product_name": product.name,
                    "category": product.category,
                },
                coverage_snapshot={
                    "product_id": product.id,
                    "product_name": product.name,
                    "category": product.category,
                    "highlights": product.highlights or [],
                },
                paid_at=now,
                issued_at=now,
            )
            await self.repository.add(policy)
            await self.session.commit()
        except (PolicyValidationError, PolicyAlreadyExistsError):
            await self.session.rollback()
            raise
        except SQLAlchemyError as exc:
            await self.session.rollback()
            logger.exception(
                "创建保单失败",
                user_id=user_id,
                product_id=product_id,
                error=str(exc),
            )
            raise PolicyCreateError() from exc

        logger.info(
            "保单创建成功",
            user_id=user_id,
            policy_id=str(policy.id),
            policy_number=policy.policy_number,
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
