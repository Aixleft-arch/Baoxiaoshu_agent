from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.claim_guide.exceptions import (
    ClaimGuidePolicyNotFoundError,
    ClaimGuideQueryError,
)
from app.modules.claim_guide.repository import ClaimGuideRepository
from app.modules.claim_guide.schemas import (
    ClaimGuideMaterial,
    ClaimGuideResponse,
    ClaimGuideStep,
)

logger = get_logger(__name__)

APPLICATION_FORM_URI = "/api/v1/claim-guides/application-form"

COMMON_NOTES = [
    "本商城不直接受理、审核或支付理赔。",
    "具体材料、时效和结论以承保公司要求为准。",
    "请在出险后尽快联系承保公司报案，避免超过合同约定的报案时效。",
]

CATEGORY_GUIDES: dict[str, dict] = {
    "medical": {
        "first_step_description": "按保单责任和就诊情况准备理赔材料。",
        "materials": [
            ("理赔申请书", True, "可下载教学版申请表参考填写。"),
            ("被保险人身份证明", True, None),
            ("保险单或电子保单", True, None),
            ("医疗费用发票及费用明细清单", True, "具体报销范围与免赔额以合同约定为准。"),
            ("诊断证明、出院小结或检查报告", True, None),
            ("收款银行卡及账户信息", True, None),
            ("其他与本次就诊相关的证明材料", False, "如转院证明、特殊药品处方等。"),
        ],
        "note": "医疗险理赔通常需提供医疗费用原始凭证，具体报销比例、免赔额及责任范围以保险合同约定为准。",
    },
    "accident": {
        "first_step_description": "按保单责任和意外事故情况准备理赔材料。",
        "materials": [
            ("理赔申请书", True, "可下载教学版申请表参考填写。"),
            ("被保险人身份证明", True, None),
            ("保险单或电子保单", True, None),
            ("意外事故证明", True, "如交通事故认定书、单位或社区证明等。"),
            ("医疗费用发票及费用明细清单", False, "涉及意外医疗费用报销时提供。"),
            ("诊断证明、病历及检查报告", True, None),
            ("伤残鉴定书", False, "申请伤残赔付时提供。"),
            ("收款银行卡及账户信息", True, None),
        ],
        "note": "意外险理赔需提供能够证明事故性质、原因及伤害程度的材料，具体责任范围以保险合同约定为准。",
    },
    "critical_illness": {
        "first_step_description": "按保单责任和确诊疾病情况准备理赔材料。",
        "materials": [
            ("理赔申请书", True, "可下载教学版申请表参考填写。"),
            ("被保险人身份证明", True, None),
            ("保险单或电子保单", True, None),
            ("医院出具的疾病诊断证明书", True, None),
            ("病理报告及检查检验报告", True, None),
            ("住院病历或门诊病历", True, None),
            ("收款银行卡及账户信息", True, None),
            ("其他与疾病确诊相关的证明材料", False, "以承保公司要求为准。"),
        ],
        "note": "重疾险理赔需提供符合合同约定疾病定义的诊断及相关检查报告，等待期等约定以保险合同为准。",
    },
    "life": {
        "first_step_description": "按保单责任和被保险人身故或全残情况准备理赔材料。",
        "materials": [
            ("理赔申请书", True, "可下载教学版申请表参考填写。"),
            ("受益人身份证明", True, None),
            ("保险单或电子保单", True, None),
            ("死亡证明或户籍注销证明", False, "申请身故保险金时提供。"),
            ("意外事故证明", False, "意外身故时提供。"),
            ("受益人与被保险人关系证明", True, None),
            ("伤残鉴定书", False, "申请全残保险金时提供。"),
            ("收款银行卡及账户信息", True, None),
        ],
        "note": "寿险理赔需提供死亡证明、受益人关系证明等材料，具体保险责任以保险合同约定为准。",
    },
}

DEFAULT_GUIDE: dict = {
    "first_step_description": "按保单责任和出险情况准备理赔材料。",
    "materials": [
        ("理赔申请书", True, "可下载教学版申请表参考填写。"),
        ("被保险人身份证明", True, None),
        ("保险单或电子保单", True, None),
        ("与出险事故相关的证明材料", True, None),
        ("收款银行卡及账户信息", True, None),
    ],
    "note": "具体理赔材料、时效和结论以承保公司要求及保险合同约定为准。",
}


class ClaimGuideService:
    """理赔指南业务逻辑层"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = ClaimGuideRepository(session)

    async def get_policy_claim_guide(self, policy_id: UUID) -> ClaimGuideResponse:
        """根据保单 ID 生成对应产品的理赔步骤、材料和注意事项"""

        try:
            row = await self.repository.get_policy_with_product(policy_id)
        except SQLAlchemyError as exc:
            logger.exception(
                "查询理赔指南失败",
                policy_id=str(policy_id),
                error=str(exc),
            )
            raise ClaimGuideQueryError() from exc

        if row is None:
            raise ClaimGuidePolicyNotFoundError()

        policy, product = row
        guide = CATEGORY_GUIDES.get(product.category, DEFAULT_GUIDE)

        steps = [
            ClaimGuideStep(
                title="准备材料",
                description=guide["first_step_description"],
            ),
            ClaimGuideStep(
                title="联系承保公司",
                description="商城仅提供指引，实际理赔申请由承保公司受理。",
            ),
            ClaimGuideStep(
                title="提交申请",
                description="按承保公司要求提交理赔申请及完整材料，并保留提交凭证。",
            ),
            ClaimGuideStep(
                title="跟进审核",
                description="关注承保公司审核进度，如需补充材料请及时提供。",
            ),
            ClaimGuideStep(
                title="领取赔款",
                description="审核通过后，按承保公司约定方式领取理赔款。",
            ),
        ]

        materials = [
            ClaimGuideMaterial(name=name, required=required, remark=remark)
            for name, required, remark in guide["materials"]
        ]

        logger.info(
            "保单理赔指南查询成功",
            policy_id=str(policy.id),
            product_id=product.id,
            category=product.category,
        )
        return ClaimGuideResponse(
            policy_id=policy.id,
            product_id=product.id,
            product_name=product.name,
            download_uri=APPLICATION_FORM_URI,
            steps=steps,
            materials=materials,
            notes=[*COMMON_NOTES, guide["note"]],
        )
