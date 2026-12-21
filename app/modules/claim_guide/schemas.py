from uuid import UUID

from app.common.schemes import BaseScheme


class ClaimGuideStep(BaseScheme):
    """理赔步骤"""

    title: str
    description: str


class ClaimGuideMaterial(BaseScheme):
    """理赔材料"""

    name: str
    required: bool
    remark: str | None = None


class ClaimGuideResponse(BaseScheme):
    """保单理赔指南响应结果"""

    policy_id: UUID
    product_id: int
    product_name: str
    download_uri: str
    steps: list[ClaimGuideStep]
    materials: list[ClaimGuideMaterial]
    notes: list[str]
