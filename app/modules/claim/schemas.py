from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from app.common.schemes import BaseScheme


class ClaimPolicySummary(BaseScheme):
    """理赔记录关联的保单摘要"""

    id: UUID
    policy_number: str


class ClaimListItem(BaseScheme):
    """理赔记录列表项"""

    id: UUID
    user_id: int
    policy_id: UUID | None = None
    claim_number: str | None = None
    claim_type: str
    amount: Decimal | None = None
    description: str | None = None
    status: str
    status_message: str
    policy: ClaimPolicySummary | None = None
    submitted_at: datetime
    updated_at: datetime


class ClaimListResponse(BaseModel):
    """理赔记录列表响应结果"""

    items: list[ClaimListItem]
