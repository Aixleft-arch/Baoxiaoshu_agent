from decimal import Decimal
from typing import Any

from pydantic import Field

from app.common.schemes import BaseScheme


class ProductResponse(BaseScheme):
    """保险产品响应结果"""
    
    id: int
    name: str
    clause_name: str
    category: str
    insurer: str
    image_url: str
    description: str
    min_premium: Decimal | None
    max_premium: Decimal | None
    target_group: str | None
    highlights: list[str]
    status: str

class ProductBrief(BaseScheme):
    """产品摘要信息"""
    id: int
    name: str
    category: str


class PremiumCalcTemplateField(BaseScheme):
    """保费试算模板字段"""
    key: str
    label: str
    type: str
    required: bool
    options: list[Any] | None = None


class PremiumCalcTemplateSchema(BaseScheme):
    """保费试算模板结构"""
    title: str
    fields: list[PremiumCalcTemplateField]


class PremiumCalcTemplateResponse(BaseScheme):
    """保费试算字段和规则模板响应结果"""
    product_id: int
    scenario: str
    schema_version: str
    schema_: PremiumCalcTemplateSchema = Field(alias="schema")