from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.common.schemes import BaseScheme


class OrderItem(BaseScheme):
    """订单中的投保产品项"""

    quote_id: UUID
    product_id: int


class OrderCreateRequest(BaseModel):
    """创建投保订单请求参数"""

    quote_ids: list[UUID] = Field(..., min_length=1, description="报价单 ID 列表")
    idempotency_key: str | None = Field(
        default=None,
        max_length=160,
        description="幂等键，重复提交时返回同一订单",
    )
    items: list[OrderItem] = Field(..., min_length=1, description="订单产品项列表")
    recommendation_snapshot: dict[str, Any] | None = Field(
        default=None,
        description="推荐方案快照",
    )

    @field_validator("idempotency_key", mode="before")
    @classmethod
    def normalize_idempotency_key(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class OrderListItem(BaseScheme):
    """订单列表项"""

    id: UUID
    user_id: int
    thread_id: UUID | None = None
    order_number: str
    confirmation_id: str | None = None
    idempotency_key: str | None = None
    items: list[OrderItem]
    quote_ids: list[UUID]
    total_premium: Decimal
    recommendation_snapshot: dict[str, Any] | None = None
    status: str
    created_at: datetime
    updated_at: datetime


class OrderListResponse(BaseModel):
    """订单列表响应结果"""

    items: list[OrderListItem]
