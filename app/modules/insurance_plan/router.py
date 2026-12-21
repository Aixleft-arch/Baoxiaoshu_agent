from typing import Annotated

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.insurance_plan.schemas import InsurancePlanListResponse, SavedInsurancePlan
from app.modules.insurance_plan.service import InsurancePlanService

router = APIRouter(prefix="/api/v1/insurance-plans", tags=["保险方案"])


def get_insurance_plan_service(session: AsyncSession = Depends(get_session)):
    yield InsurancePlanService(session)


@router.get("", response_model=InsurancePlanListResponse)
async def list_insurance_plans(
    user_id: Annotated[int, Header(alias="x-user-id")],
    service: InsurancePlanService = Depends(get_insurance_plan_service),
) -> InsurancePlanListResponse:
    """查询当前用户的保险方案列表"""
    return await service.list_user_plans(user_id)


@router.get("/current", response_model=SavedInsurancePlan)
async def get_current_insurance_plan(
    user_id: Annotated[int, Header(alias="x-user-id")],
    service: InsurancePlanService = Depends(get_insurance_plan_service),
) -> SavedInsurancePlan:
    """查询当前用户的保险方案"""
    return await service.get_current_plan(user_id)