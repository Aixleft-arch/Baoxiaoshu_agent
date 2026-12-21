from uuid import UUID
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.infra.database import get_session
from app.modules.auth.models import User
from app.modules.order.schemas import (
    OrderCreateRequest,
    OrderListItem,
    OrderListResponse,
)
from app.modules.order.service import OrderService

router = APIRouter(prefix="/api/v1/orders", tags=["订单管理"])


def get_order_service(session: AsyncSession = Depends(get_session)):
    yield OrderService(session)


@router.get("", response_model=OrderListResponse)
async def list_orders(
    current_user: User = Depends(get_current_user),
    service: OrderService = Depends(get_order_service),
) -> OrderListResponse:
    """查询当前用户创建的全部投保订单"""
    return await service.list_user_orders(current_user.id)


@router.post("", response_model=OrderListItem)
async def create_order(
    request: OrderCreateRequest,
    current_user: User = Depends(get_current_user),
    service: OrderService = Depends(get_order_service),
) -> OrderListItem:
    """创建投保订单，支持幂等键重复提交"""
    return await service.create_order(current_user.id, request)

@router.get("/{order_id}", response_model=OrderListItem)
async def get_order(
    order_id: UUID,
    current_user: User = Depends(get_current_user),
    service: OrderService = Depends(get_order_service),
) -> OrderListItem:
    """查询投保订单详情"""
    return await service.get_user_order(order_id, current_user.id)

@router.post("/{order_id}/cancel", response_model=OrderListItem)
async def cancel_order(
    order_id: UUID,
    current_user: User = Depends(get_current_user),
    service: OrderService = Depends(get_order_service),
) -> OrderListItem:
    """取消投保订单"""
    return await service.cancel_order(order_id, current_user.id)
