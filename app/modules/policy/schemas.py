from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from app.common.schemes import BaseScheme


class PolicyProductSummary(BaseScheme):
    """保单关联的产品摘要"""

    id: int
    name: str
    category: str


class PolicyListItem(BaseScheme):
    """保单列表项"""

    id: UUID
    user_id: int
    product_id: int
    policy_number: str
    application_no: str | None = None
    status: str
    effective_at: datetime
    expires_at: datetime | None = None
    holder_name: str | None = None
    insured_name: str | None = None
    coverage_amount: Decimal | None = None
    premium_amount: Decimal | None = None
    payment_frequency: str | None = None
    beneficiary: dict[str, Any] | None = None
    coverage_snapshot: dict[str, Any] | None = None
    product: PolicyProductSummary


class PolicyListResponse(BaseModel):
    """保单列表响应结果"""

    items: list[PolicyListItem]
