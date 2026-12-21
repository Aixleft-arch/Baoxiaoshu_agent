from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.infra.database import get_session
from app.modules.auth.models import User
from app.modules.claim.schemas import ClaimListItem, ClaimListResponse
from app.modules.claim.service import ClaimService

router = APIRouter(prefix="/api/v1/claims", tags=["理赔管理"])


def get_claim_service(session: AsyncSession = Depends(get_session)):
    yield ClaimService(session)


@router.get("", response_model=ClaimListResponse)
async def list_claims(
    policy_id: UUID | None = Query(default=None, description="按保单 ID 筛选"),
    status: str | None = Query(default=None, description="按理赔状态筛选"),
    current_user: User = Depends(get_current_user),
    service: ClaimService = Depends(get_claim_service),
) -> ClaimListResponse:
    """查询当前用户的理赔记录，可按保单或状态筛选"""
    return await service.list_user_claims(current_user.id, policy_id, status)


@router.get("/{claim_id}", response_model=ClaimListItem)
async def get_claim(
    claim_id: UUID,
    current_user: User = Depends(get_current_user),
    service: ClaimService = Depends(get_claim_service),
) -> ClaimListItem:
    """按理赔记录 ID 查询当前用户的理赔详情"""
    return await service.get_user_claim(claim_id, current_user.id)

