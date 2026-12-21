from uuid import UUID
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.insurance_plan.schemas import InsurancePlanListResponse, SaveRecommendationPlanInput, SavedInsurancePlan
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


@router.put("/current",response_model=SavedInsurancePlan)
async def update_current_insurance_plan(
    user_id: Annotated[int, Header(alias="x-user-id")],
    plan: SaveRecommendationPlanInput,
    service: InsurancePlanService = Depends(get_insurance_plan_service),
) -> SavedInsurancePlan:
    """更新当前用户的保险方案"""
    return await service.update_current_plan(user_id, plan)


@router.get("/{plan_id}", response_model=SavedInsurancePlan)
async def get_insurance_plan(
    plan_id: UUID,
    user_id: Annotated[int, Header(alias="x-user-id")],
    service: InsurancePlanService = Depends(get_insurance_plan_service),
) -> SavedInsurancePlan:
    """按 ID 查询当前用户的保险方案"""
    return await service.get_plan(plan_id, user_id)


@router.patch("/{plan_id}/items/{item_id}/insured", response_model=SavedInsurancePlan)
async def mark_insurance_plan_item_insured(
    plan_id: UUID,
    item_id: UUID,
    user_id: Annotated[int, Header(alias="x-user-id")],
    service: InsurancePlanService = Depends(get_insurance_plan_service),
) -> SavedInsurancePlan:
    """将指定保险方案项标记为已投保，并同步生成教学保单数据。"""
    return await service.mark_plan_item_insured(plan_id, item_id, user_id)