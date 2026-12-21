from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.product.schemas import ProductBrief, ProductResponse


class RecommendationPlanItemInput(BaseModel):
    """推荐方案中的产品项输入"""

    product_id: int = Field(..., gt=0, description="保险产品 ID，必须来自候选产品查询结果")
    category: str = Field(..., min_length=1, max_length=120, description="保险产品分类")
    priority: int = Field(default=1, ge=1, description="方案内展示顺序，从 1 开始")
    recommendation_reason: str | None = Field(default=None, description="推荐该产品的理由")
    annual_premium_budget: Decimal | None = Field(
        default=None,
        ge=0,
        description="产品年缴预算参考（元）",
    )

    @field_validator("recommendation_reason")
    @classmethod
    def normalize_recommendation_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class SaveRecommendationPlanInput(BaseModel):
    """保存推荐方案的输入参数"""

    plan_name: str = Field(..., min_length=1, max_length=120, description="方案名称")
    summary: str | None = Field(default=None, description="方案整体说明")
    insured_profile: dict[str, Any] = Field(
        default_factory=dict,
        description="推荐时使用的被保险人画像，如年龄、职业、预算等",
    )
    annual_premium_budget: Decimal | None = Field(
        default=None,
        ge=0,
        description="组合年缴预算参考（元）",
    )
    items: list[RecommendationPlanItemInput] = Field(
        ...,
        min_length=1,
        max_length=10,
        description="推荐方案包含的产品项列表",
    )

    @field_validator("plan_name", mode="before")
    @classmethod
    def normalize_plan_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("summary", mode="before")
    @classmethod
    def normalize_summary(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class PlanPreviewItem(BaseModel):
    """待用户确认的方案产品项"""

    product_id: int
    product_name: str
    category: str
    priority: int
    recommendation_reason: str | None = None
    annual_premium_budget: Decimal | None = None


class PlanPreview(BaseModel):
    """待用户确认的方案预览"""

    plan_name: str
    summary: str | None = None
    insured_profile: dict[str, Any] = Field(default_factory=dict)
    annual_premium_budget: Decimal | None = None
    items: list[PlanPreviewItem]
    confirm_info: str = "请确认是否保存该推荐方案"

    def to_confirmation_payload(self) -> dict[str, Any]:
        """转换为前端确认卡片可识别的 interrupt 负载"""

        return {
            "plan": {
                "name": self.plan_name,
                "plan_name": self.plan_name,
                "summary": self.summary,
                "insured_profile": self.insured_profile,
                "annual_premium_budget": _decimal_to_number(self.annual_premium_budget),
                "items": [
                    {
                        "product_id": item.product_id,
                        "name": item.product_name,
                        "product_name": item.product_name,
                        "category": item.category,
                        "priority": item.priority,
                        "recommendation_reason": item.recommendation_reason,
                        "annual_premium_budget": _decimal_to_number(
                            item.annual_premium_budget
                        ),
                    }
                    for item in self.items
                ],
            },
            "confirm_info": self.confirm_info,
            "action": ["approve", "reject"],
        }


class SavedInsurancePlanItem(BaseModel):
    """保存后的方案产品项"""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    plan_id: UUID
    product_id: int
    category: str
    priority: int
    recommendation_reason: str | None = None
    annual_premium_budget: Decimal | None = None
    status: str
    product: ProductBrief


class SavedInsurancePlan(BaseModel):
    """保存后的保险推荐方案"""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: int
    plan_name: str
    summary: str | None = None
    budget_note: str | None = None
    insured_profile: dict[str, Any] = Field(default_factory=dict)
    status: str
    annual_premium_budget: Decimal | None = None
    version: int = 1
    items: list[SavedInsurancePlanItem]


class InsurancePlanListResponse(BaseModel):
    """保险方案列表响应结果"""

    items: list[SavedInsurancePlan]

class UpdateCurrentPlanInput(BaseModel):
    """创建或更新当前用户的保险方案及方案项"""

    plan_name: str = Field(..., min_length=1, max_length=120, description="方案名称")
    summary: str | None = Field(default=None, description="方案整体说明")
    budget_note: str | None = Field(default=None, description="预算说明")
    insured_profile: dict[str, Any] = Field(
        default_factory=dict,
        description="推荐时使用的被保险人画像，如年龄、职业、预算等",
    )
    items: list[RecommendationPlanItemInput] = Field(
        ...,
        min_length=1,
        max_length=10,
        description="推荐方案包含的方案项",
    )



def _decimal_to_number(value: Decimal | None) -> float | None:
    if value is None:
        return None
    return float(value)
