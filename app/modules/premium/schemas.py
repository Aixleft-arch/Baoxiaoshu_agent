from typing import Any

from pydantic import BaseModel, Field

from app.common.schemes import BaseScheme


class PremiumCalculateRequest(BaseModel):
    """保费试算请求参数"""

    product_id: int | None = Field(default=None, description="产品 ID")
    scenario: str = Field(
        default="premium_by_coverage",
        description="试算场景，默认 premium_by_coverage",
    )
    answers: dict[str, Any] | None = Field(
        default=None,
        description="用户填写的试算项",
    )


class PremiumBreakdownItem(BaseScheme):
    """保费明细项"""

    item: str
    name: str
    premium: str
    source: dict[str, Any]


class PremiumCalculateResponse(BaseScheme):
    """保费试算响应结果"""

    quote_id: str
    product_id: int
    plan_code: str
    pricing_mode: str
    annual_premium: str
    payment_frequency: str
    breakdown: list[PremiumBreakdownItem]
    warnings: list[str]
    expires_at: str
