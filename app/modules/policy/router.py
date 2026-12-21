from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.infra.database import get_session
from app.modules.auth.models import User
from app.modules.policy.schemas import PolicyListItem, PolicyListResponse
from app.modules.policy.service import PolicyService

router = APIRouter(prefix="/api/v1/policies", tags=["保单管理"])


def get_policy_service(session: AsyncSession = Depends(get_session)):
    yield PolicyService(session)


@router.get("", response_model=PolicyListResponse)
async def list_policies(
    status: str = Query(default="active", description="保单状态筛选，默认 active"),
    current_user: User = Depends(get_current_user),
    service: PolicyService = Depends(get_policy_service),
) -> PolicyListResponse:
    """查询当前用户指定状态的保单列表"""
    return await service.list_user_policies(current_user.id, status)

@router.get("/{policy_id}", response_model=PolicyListItem)
async def get_policy(
    policy_id: UUID,
    current_user: User = Depends(get_current_user),
    service: PolicyService = Depends(get_policy_service),
) -> PolicyListItem:
    """按保单 ID 查询当前用户的保单详情"""
    return await service.get_user_policy(policy_id, current_user.id)
