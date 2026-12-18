from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.premium.schemas import (
    PremiumCalculateRequest,
    PremiumCalculateResponse,
)
from app.modules.premium.service import PremiumService

router = APIRouter(prefix="/api/v1/premium", tags=["保费试算"])


def get_premium_service(session: AsyncSession = Depends(get_session)):
    yield PremiumService(session)


@router.post("/calculate", response_model=PremiumCalculateResponse)
async def calculate_premium(
    request: PremiumCalculateRequest,
    service: PremiumService = Depends(get_premium_service),
) -> PremiumCalculateResponse:
    """根据产品、方案和被保人信息生成教学用模拟保费试算结果"""
    return await service.calculate(request)
