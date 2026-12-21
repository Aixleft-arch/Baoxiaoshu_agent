from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.claim.exceptions import (
    ClaimNotFoundError,
    ClaimQueryError,
    InvalidClaimStatusError,
)
from app.modules.claim.models import Claim
from app.modules.claim.repository import ClaimRepository
from app.modules.claim.schemas import (
    ClaimListItem,
    ClaimListResponse,
    ClaimPolicySummary,
)
from app.modules.policy.models import Policy

logger = get_logger(__name__)

ALLOWED_CLAIM_STATUSES = {
    "submitted",
    "reviewing",
    "approved",
    "rejected",
    "paid",
}

CLAIM_STATUS_MESSAGES = {
    "submitted": "理赔申请已提交，等待保险公司受理",
    "reviewing": "保险公司正在审核材料，可能要求补充资料",
    "approved": "理赔申请已通过审核，等待赔付",
    "rejected": "理赔申请未通过审核",
    "paid": "理赔款项已支付完成",
}


class ClaimService:
    """理赔业务逻辑层"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = ClaimRepository(session)

    async def list_user_claims(
        self,
        user_id: int,
        policy_id: UUID | None = None,
        status: str | None = None,
    ) -> ClaimListResponse:
        """查询当前用户的理赔记录，可按保单或状态筛选"""

        normalized_status = status.strip().lower() if status else None
        if normalized_status and normalized_status not in ALLOWED_CLAIM_STATUSES:
            raise InvalidClaimStatusError()

        try:
            rows = await self.repository.list_by_user(
                user_id=user_id,
                policy_id=policy_id,
                status=normalized_status,
            )
        except SQLAlchemyError as exc:
            logger.exception(
                "查询理赔记录失败",
                user_id=user_id,
                policy_id=str(policy_id) if policy_id else None,
                status=normalized_status,
                error=str(exc),
            )
            raise ClaimQueryError() from exc

        logger.info(
            "理赔记录列表查询成功",
            user_id=user_id,
            policy_id=str(policy_id) if policy_id else None,
            status=normalized_status,
            claim_count=len(rows),
        )
        return ClaimListResponse(
            items=[
                self._build_claim_item(claim, policy)
                for claim, policy in rows
            ]
        )

    async def get_user_claim(
        self,
        claim_id: UUID,
        user_id: int,
    ) -> ClaimListItem:
        """按理赔记录 ID 查询当前用户的理赔详情"""

        try:
            row = await self.repository.get_by_id(claim_id, user_id)
        except SQLAlchemyError as exc:
            logger.exception(
                "查询理赔记录详情失败",
                user_id=user_id,
                claim_id=str(claim_id),
                error=str(exc),
            )
            raise ClaimQueryError() from exc

        if row is None:
            raise ClaimNotFoundError()

        claim, policy = row
        logger.info(
            "理赔记录详情查询成功",
            user_id=user_id,
            claim_id=str(claim.id),
        )
        return self._build_claim_item(claim, policy)

    def _build_claim_item(
        self,
        claim: Claim,
        policy: Policy | None,
    ) -> ClaimListItem:
        """组装单条理赔记录列表项"""

        return ClaimListItem(
            id=claim.id,
            user_id=claim.user_id,
            policy_id=claim.policy_id,
            claim_number=claim.claim_number,
            claim_type=claim.claim_type,
            amount=claim.amount,
            description=claim.description,
            status=claim.status,
            status_message=CLAIM_STATUS_MESSAGES.get(claim.status, ""),
            policy=(
                ClaimPolicySummary(
                    id=policy.id,
                    policy_number=policy.policy_number,
                )
                if policy is not None
                else None
            ),
            submitted_at=claim.submitted_at,
            updated_at=claim.updated_at,
        )
