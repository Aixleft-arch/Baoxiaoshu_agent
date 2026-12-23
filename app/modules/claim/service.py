from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.claim.exceptions import (
    ClaimCreateError,
    ClaimNotFoundError,
    ClaimQueryError,
    ClaimUpdateError,
    ClaimValidationError,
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
from app.modules.policy.repository import PolicyRepository

logger = get_logger(__name__)

ALLOWED_CLAIM_STATUSES = {
    "submitted",
    "reviewing",
    "approved",
    "rejected",
    "paid",
}

ALLOWED_CLAIM_TYPES = {
    "medical",
    "accident",
    "critical_illness",
    "life",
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
        self.policy_repository = PolicyRepository(session)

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

    async def create_claim(
        self,
        user_id: int,
        claim_type: str,
        policy_number: str,
        *,
        amount: Decimal | None = None,
        description: str | None = None,
    ) -> ClaimListItem:
        """为当前用户的保单创建理赔申请"""

        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
            raise ClaimValidationError("用户身份无效，无法创建理赔申请")
        normalized_type = (claim_type or "").strip().lower()
        if normalized_type not in ALLOWED_CLAIM_TYPES:
            raise ClaimValidationError(
                "理赔类型不合法，可选值为 medical、accident、critical_illness、life"
            )
        normalized_policy_number = (policy_number or "").strip()
        if not normalized_policy_number:
            raise ClaimValidationError("请提供保单号")
        if amount is not None and amount < 0:
            raise ClaimValidationError("理赔金额不能为负数")

        try:
            policy = await self.policy_repository.get_by_policy_number(
                normalized_policy_number,
                user_id=user_id,
            )
            if policy is None:
                raise ClaimValidationError("保单不存在或不属于当前用户，请核对保单号")

            now = datetime.now(UTC)
            claim = Claim(
                id=uuid4(),
                user_id=user_id,
                policy_id=policy.id,
                product_id=policy.product_id,
                claim_number=f"CLM-{now:%Y%m%d%H%M%S}-{uuid4().hex[:8].upper()}",
                claim_type=normalized_type,
                amount=amount,
                description=description.strip() if description and description.strip() else None,
                status="submitted",
                submitted_at=now,
            )
            await self.repository.add(claim)
            await self.session.flush()
            await self.session.refresh(claim)
            result = self._build_claim_item(claim, policy)
            await self.session.commit()
        except (ClaimValidationError, ClaimNotFoundError):
            await self.session.rollback()
            raise
        except SQLAlchemyError as exc:
            await self.session.rollback()
            logger.exception(
                "创建理赔申请失败",
                user_id=user_id,
                policy_number=normalized_policy_number,
                error=str(exc),
            )
            raise ClaimCreateError() from exc

        logger.info(
            "理赔申请创建成功",
            user_id=user_id,
            claim_id=str(result.id),
            claim_number=result.claim_number,
            claim_type=normalized_type,
        )
        return result

    async def update_claim_progress(
        self,
        user_id: int,
        claim_number: str,
        status: str,
        description: str | None = None,
    ) -> ClaimListItem:
        """更新当前用户指定报案号的理赔进度状态"""

        normalized_number = (claim_number or "").strip()
        if not normalized_number:
            raise ClaimValidationError("请提供报案号")
        normalized_status = (status or "").strip().lower()
        if normalized_status not in ALLOWED_CLAIM_STATUSES:
            raise InvalidClaimStatusError()

        try:
            row = await self.repository.get_by_claim_number(
                user_id=user_id,
                claim_number=normalized_number,
            )
            if row is None:
                raise ClaimNotFoundError()

            claim, policy = row
            claim.status = normalized_status
            if description is not None and description.strip():
                claim.description = description.strip()
            await self.session.flush()
            await self.session.refresh(claim)
            result = self._build_claim_item(claim, policy)
            await self.session.commit()
        except (ClaimValidationError, InvalidClaimStatusError, ClaimNotFoundError):
            await self.session.rollback()
            raise
        except SQLAlchemyError as exc:
            await self.session.rollback()
            logger.exception(
                "更新理赔进度失败",
                user_id=user_id,
                claim_number=normalized_number,
                error=str(exc),
            )
            raise ClaimUpdateError() from exc

        logger.info(
            "理赔进度更新成功",
            user_id=user_id,
            claim_number=normalized_number,
            status=normalized_status,
        )
        return result

    async def submit_claim_materials(
        self,
        user_id: int,
        claim_number: str,
        materials: list[str],
    ) -> ClaimListItem:
        """记录当前用户理赔申请提交的材料清单"""

        normalized_number = (claim_number or "").strip()
        if not normalized_number:
            raise ClaimValidationError("请提供报案号")
        normalized_materials = [
            material.strip()
            for material in (materials or [])
            if isinstance(material, str) and material.strip()
        ]
        if not normalized_materials:
            raise ClaimValidationError("请至少提交一项理赔材料")
        if len(normalized_materials) > 20:
            raise ClaimValidationError("单次最多提交 20 项理赔材料")

        try:
            row = await self.repository.get_by_claim_number(
                user_id=user_id,
                claim_number=normalized_number,
            )
            if row is None:
                raise ClaimNotFoundError()

            claim, policy = row
            now = datetime.now(UTC)
            material_record = (
                f"[理赔材料提交 {now:%Y-%m-%d %H:%M}] "
                f"{'、'.join(normalized_materials)}"
            )
            claim.description = (
                f"{claim.description}\n{material_record}"
                if claim.description
                else material_record
            )
            await self.session.flush()
            await self.session.refresh(claim)
            result = self._build_claim_item(claim, policy)
            await self.session.commit()
        except (ClaimValidationError, ClaimNotFoundError):
            await self.session.rollback()
            raise
        except SQLAlchemyError as exc:
            await self.session.rollback()
            logger.exception(
                "提交理赔材料失败",
                user_id=user_id,
                claim_number=normalized_number,
                error=str(exc),
            )
            raise ClaimUpdateError() from exc

        logger.info(
            "理赔材料提交成功",
            user_id=user_id,
            claim_number=normalized_number,
            material_count=len(normalized_materials),
        )
        return result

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
