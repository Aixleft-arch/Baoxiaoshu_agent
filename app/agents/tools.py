from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from langchain.tools import ToolRuntime, tool
from langgraph.config import get_stream_writer
from langgraph.types import interrupt
from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import ApplicationError
from app.core.logging import get_logger
from app.infra.database import AsyncSessionFactory
from app.modules.claim.schemas import ClaimListItem
from app.modules.claim.service import ClaimService
from app.modules.claim_guide.schemas import ClaimGuideResponse
from app.modules.claim_guide.service import ClaimGuideService
from app.modules.insurance_plan.schemas import (
    SaveRecommendationPlanInput,
    SavedInsurancePlan,
)
from app.modules.insurance_plan.service import InsurancePlanService
from app.modules.policy.repository import PolicyRepository
from app.modules.policy.schemas import PolicyListItem
from app.modules.policy.service import PolicyService
from app.modules.premium.schemas import PremiumCalculateRequest
from app.modules.premium.service import PremiumService
from app.modules.product.models import Product
from app.modules.product.schemas import ProductResponse
from app.modules.product.service import ProductService

logger = get_logger(__name__)

POLICY_STATUS_LABELS = {
    "pending": "待生效",
    "active": "生效中",
    "expired": "已失效",
    "terminated": "已终止",
}

CLAIM_TYPE_LABELS = {
    "medical": "医疗险",
    "accident": "意外险",
    "critical_illness": "重疾险",
    "life": "寿险",
}

@tool
async def query_candidate_products(
    categories:list[str],
    premium:Decimal | None = None,
    limit_per_category:int = 5,
):
    """
       根据险种和保费条件查询可用于推荐的候选保险产品。当用户咨询具体保险产品或需要保险产品推荐时使用。

       Args:
           categories: 产品分类列表，可选值为 medical、critical_illness、life、accident。
           premium_min: 最低保费上限，可选参数，只返回最低保费小于该值的产品。
           limit_per_category: 每个险种最多返回的产品数量，可选参数，默认5。
    """
    async with AsyncSessionFactory() as session:
        service = ProductService(session)

        products:list[Product] = await service.list_candidates(
            categories, premium,
            limit_per_category
        )

        return jsonable_encoder(products)


@tool
async def query_product_clause(
    query: str,
    k: int,
    product_id: int,
) -> str:
    """查询指定保险产品的条款内容。

    Args:
        query: 需要从保险条款中查询的问题。
        k: 返回的保险条款数量，可选参数，默认3。
        product_id: 保险产品ID。
    """
    from app.rag import retriever
    from app.rag.models import ParentChunk
    
    chunks:list[ParentChunk] = await retriever.retrieve(query, k, product_id)
    if not chunks:
        return "没有查询到相关保险条款。"

    # 1.整理引用信息，source_id 取父块ID前8位，方便模型在回答中准确标注
    sources = [
        {
            "source_id": str(chunk.id).replace("-", "")[:8],
            "chunk_id": str(chunk.id),
            "product_id": chunk.product_id,
            "clause_name": chunk.clause_name,
            "section_path": chunk.section_path,
            "content": chunk.content,
        }
        for chunk in chunks
    ]

    # 2.将检索命中的条款作为引用信息推送到流式事件，供前端展示和历史接口回放
    get_stream_writer()({
        "type": "additional_info",
        "data": {"sources": sources},
    })

    # 3.返回给模型的文本带上 source_id，供模型在回答中标注引用
    return "\n\n".join(
        f"source_id：{source['source_id']}\n"
        f"章节：{' > '.join(source['section_path'])}\n"
        f"内容：{source['content']}"
        for source in sources
    )


@tool
async def save_recommendation_plan(
    plan: SaveRecommendationPlanInput,
    runtime: ToolRuntime,
) -> str:
    """保存推荐给用户的保险方案，保存前必须经过用户确认。

    使用时机：
    - 已调用 query_candidate_products 查询候选产品，并已为用户组合好推荐方案后使用；
    - plan.items 中至少包含一个产品，product_id 必须来自 query_candidate_products 的返回结果，不能编造；
    - 同一轮不要重复调用本工具。

    调用后系统会暂停流程并向前端展示确认卡片，只有用户确认后才会真正写入数据库；
    如果用户取消或拒绝，请根据用户反馈调整方案，不要直接重复调用本工具。
    """

    # 1.获取当前登录用户，只信任运行时配置，不接受模型传入的 user_id
    user_id = _get_runtime_user_id(runtime)
    if user_id is None:
        return "保存方案失败：无法识别当前用户，请重新登录后再试。"

    # 2.只读校验并生成确认预览，不写入数据库
    try:
        async with AsyncSessionFactory() as session:
            service = InsurancePlanService(session)
            preview = await service.preview_recommendation_plan(user_id, plan)
    except ApplicationError as exc:
        logger.warning(
            "推荐方案校验失败",
            user_id=user_id,
            error=exc.message,
        )
        return f"保存方案失败：{exc.message}"

    # 3.通过 LangGraph interrupt 人工确认，禁止由模型调用工具跳过确认
    decision = interrupt(preview.to_confirmation_payload())
    action, reject_reason = _parse_plan_decision(decision)

    if action != "approve":
        logger.info(
            "用户取消保存推荐方案",
            user_id=user_id,
            action=action,
            reject_reason=reject_reason,
        )
        if reject_reason:
            return (
                f"用户暂未确认保存该推荐方案，拒绝原因：{reject_reason}。"
                "请根据用户反馈调整方案，不要直接再次调用保存工具。"
            )
        return "用户已取消保存该推荐方案。请询问用户需要调整的地方，不要重复调用保存工具。"

    # 4.用户确认后落库
    try:
        async with AsyncSessionFactory() as session:
            service = InsurancePlanService(session)
            saved_plan = await service.save_recommendation_plan(user_id, plan)
    except ApplicationError as exc:
        logger.warning(
            "推荐方案保存失败",
            user_id=user_id,
            error=exc.message,
        )
        return f"保存方案失败：{exc.message}"

    return _format_saved_plan(saved_plan)


def _get_runtime_user_id(runtime: ToolRuntime) -> int | None:
    """从图运行配置中读取当前用户 ID"""

    configurable = runtime.config.get("configurable") or {}
    raw_user_id: Any = configurable.get("user_id")
    try:
        user_id = int(raw_user_id)
    except (TypeError, ValueError):
        return None
    return user_id if user_id > 0 else None


def _parse_plan_decision(decision: Any) -> tuple[str, str | None]:
    """解析用户确认结果，兼容 dict 和字符串两种恢复值"""

    if isinstance(decision, dict):
        action = str(decision.get("action", "")).strip().lower()
        reason = decision.get("reject_reason") or decision.get("reason")
        normalized_reason = str(reason).strip() if reason else None
        return action, normalized_reason or None
    if isinstance(decision, str):
        return decision.strip().lower(), None
    return "", None


def _format_saved_plan(saved_plan: SavedInsurancePlan) -> str:
    """组装保存成功后的工具返回文本"""

    lines = [
        "推荐方案已保存到数据库。",
        f"方案ID：{saved_plan.id}",
        f"方案名称：{saved_plan.plan_name}",
    ]
    if saved_plan.summary:
        lines.append(f"方案说明：{saved_plan.summary}")
    if saved_plan.annual_premium_budget is not None:
        lines.append(f"年缴预算参考：{saved_plan.annual_premium_budget} 元")
    lines.append("推荐产品：")
    for index, item in enumerate(saved_plan.items, start=1):
        product_name = item.product.name or f"产品 {item.product_id}"
        detail = f"{index}. {product_name}（product_id={item.product_id}，priority={item.priority}"
        if item.annual_premium_budget is not None:
            detail += f"，预算参考 {item.annual_premium_budget} 元/年"
        detail += "）"
        lines.append(detail)
        if item.recommendation_reason:
            lines.append(f"   推荐理由：{item.recommendation_reason}")
    return "\n".join(lines)

@tool
async def query_policy(
    runtime: ToolRuntime,
    policy_number: str | None = None,
    limit: int = 5,
) -> str:
    """查询当前用户的保单信息，可按保单号精确查询。

    Args:
        policy_number: 保单号，可选；提供时按保单号精确查询，不提供时返回当前用户的生效保单。
        limit: 最多返回的保单数量，默认 5，范围 1~20。
    """

    # 1.获取当前登录用户，只信任运行时配置，不接受模型传入的 user_id
    user_id = _get_runtime_user_id(runtime)
    if user_id is None:
        return "查询保单失败：无法识别当前用户，请重新登录后再试。"

    normalized_policy_number = policy_number.strip() if policy_number else None
    if normalized_policy_number == "":
        normalized_policy_number = None
    normalized_limit = max(1, min(limit, 20))

    # 2.复用保单模块的业务逻辑查询当前用户保单
    try:
        async with AsyncSessionFactory() as session:
            service = PolicyService(session)
            response = await service.list_user_policies(user_id=user_id)
            policies: list[PolicyListItem] = response.items

            if normalized_policy_number:
                policies = [
                    policy
                    for policy in policies
                    if policy.policy_number == normalized_policy_number
                ]
                # 若生效保单中未找到，继续查询其他状态，避免漏掉已失效/待生效保单
                if not policies:
                    for status in ("pending", "expired", "terminated"):
                        other_response = await service.list_user_policies(
                            user_id=user_id,
                            status=status,
                        )
                        matched = [
                            policy
                            for policy in other_response.items
                            if policy.policy_number == normalized_policy_number
                        ]
                        if matched:
                            policies = matched
                            break
    except ApplicationError as exc:
        logger.warning(
            "查询保单失败",
            user_id=user_id,
            policy_number=normalized_policy_number,
            error=exc.message,
        )
        return f"查询保单失败：{exc.message}"

    policies = policies[:normalized_limit]
    if not policies:
        if normalized_policy_number:
            return (
                f"未查询到保单号为 {normalized_policy_number} 的保单，"
                "请核对保单号是否正确，或联系人工客服核实。"
            )
        return "当前用户暂无生效中的保单。"

    return _format_policies(policies)


def _format_policies(
    policies: list[PolicyListItem],
    title: str | None = None,
) -> str:
    """将保单查询结果组装为模型易读的文本"""

    lines = [title or f"共查询到 {len(policies)} 份保单："]
    for index, policy in enumerate(policies, start=1):
        status_label = POLICY_STATUS_LABELS.get(policy.status, policy.status)
        effective_at = policy.effective_at.strftime("%Y-%m-%d")
        expires_at = (
            policy.expires_at.strftime("%Y-%m-%d")
            if policy.expires_at is not None
            else "长期/未设置"
        )
        lines.append(
            f"{index}. 保单号：{policy.policy_number}，"
            f"产品：{policy.product.name}（product_id={policy.product_id}，"
            f"险种：{policy.product.category}），"
            f"状态：{status_label}（{policy.status}）"
        )
        lines.append(
            f"   保障期间：{effective_at} 至 {expires_at}"
        )
        if policy.insured_name:
            lines.append(f"   被保人：{policy.insured_name}")
        if policy.holder_name:
            lines.append(f"   投保人：{policy.holder_name}")
        if policy.coverage_amount is not None:
            lines.append(f"   保额：{policy.coverage_amount}")
        if policy.premium_amount is not None:
            lines.append(f"   保费：{policy.premium_amount}")
        if policy.payment_frequency:
            lines.append(f"   缴费频率：{policy.payment_frequency}")
    return "\n".join(lines)


@tool
async def query_claim_progress(
    runtime: ToolRuntime,
    claim_number: str | None = None,
    policy_number: str | None = None,
    limit: int = 5,
) -> str:
    """查询当前用户的理赔进度，可按报案号或保单号筛选。

    Args:
        claim_number: 报案号/理赔单号，可选；提供时按报案号精确查询。
        policy_number: 保单号，可选；提供时查询该保单下的理赔记录。
        limit: 最多返回的理赔记录数量，默认 5，范围 1~20。
    """

    # 1.获取当前登录用户，只信任运行时配置，不接受模型传入的 user_id
    user_id = _get_runtime_user_id(runtime)
    if user_id is None:
        return "查询理赔进度失败：无法识别当前用户，请重新登录后再试。"

    normalized_claim_number = claim_number.strip().upper() if claim_number else None
    if normalized_claim_number == "":
        normalized_claim_number = None
    normalized_policy_number = policy_number.strip().upper() if policy_number else None
    if normalized_policy_number == "":
        normalized_policy_number = None
    normalized_limit = max(1, min(limit, 20))

    # 2.复用理赔模块的业务逻辑查询当前用户理赔记录
    try:
        async with AsyncSessionFactory() as session:
            service = ClaimService(session)
            response = await service.list_user_claims(user_id=user_id)
            claims: list[ClaimListItem] = response.items
    except ApplicationError as exc:
        logger.warning(
            "查询理赔进度失败",
            user_id=user_id,
            claim_number=normalized_claim_number,
            policy_number=normalized_policy_number,
            error=exc.message,
        )
        return f"查询理赔进度失败：{exc.message}"

    # 3.按报案号或保单号过滤
    if normalized_claim_number:
        claims = [
            claim
            for claim in claims
            if claim.claim_number
            and claim.claim_number.strip().upper() == normalized_claim_number
        ]
    if normalized_policy_number:
        claims = [
            claim
            for claim in claims
            if claim.policy
            and claim.policy.policy_number.strip().upper() == normalized_policy_number
        ]

    claims = claims[:normalized_limit]
    if not claims:
        if normalized_claim_number:
            return (
                f"未查询到报案号为 {normalized_claim_number} 的理赔记录，"
                "请核对报案号是否正确，或联系人工客服核实。"
            )
        if normalized_policy_number:
            return (
                f"未查询到保单号 {normalized_policy_number} 对应的理赔记录，"
                "请核对保单号是否正确，或联系人工客服核实。"
            )
        return "当前用户暂无理赔记录。"

    return _format_claims(claims)


def _format_claims(
    claims: list[ClaimListItem],
    title: str | None = None,
) -> str:
    """将理赔进度查询结果组装为模型易读的文本"""

    lines = [title or f"共查询到 {len(claims)} 条理赔记录："]
    for index, claim in enumerate(claims, start=1):
        claim_type_label = CLAIM_TYPE_LABELS.get(
            claim.claim_type,
            claim.claim_type,
        )
        claim_number_text = claim.claim_number or "暂无报案号"
        lines.append(
            f"{index}. 报案号：{claim_number_text}，"
            f"理赔类型：{claim_type_label}，"
            f"当前状态：{claim.status_message or claim.status}（{claim.status}）"
        )
        if claim.policy is not None:
            lines.append(f"   关联保单号：{claim.policy.policy_number}")
        if claim.amount is not None:
            lines.append(f"   申请金额：{claim.amount}")
        if claim.description:
            lines.append(f"   说明/进度记录：{claim.description}")
        lines.append(
            f"   提交时间：{claim.submitted_at.strftime('%Y-%m-%d %H:%M')}，"
            f"最近更新：{claim.updated_at.strftime('%Y-%m-%d %H:%M')}"
        )
    return "\n".join(lines)


@tool
async def calculate_premium(
    product_id: int,
    answers: dict[str, Any] | None = None,
    scenario: str = "premium_by_coverage",
) -> str:
    """根据保险产品和被保人参数进行保费试算。

    使用时机：智能投保流程中的保费试算步骤。
    answers 可填写产品试算所需参数，例如 plan_code、insured.age、insured.gender、
    insured.social_security、insured.occupation_class、coverage.coverage_amount 等，
    具体必填项以产品试算模板为准；缺少参数时先向用户追问。
    """

    try:
        async with AsyncSessionFactory() as session:
            service = PremiumService(session)
            quote = await service.calculate(
                PremiumCalculateRequest(
                    product_id=product_id,
                    scenario=scenario,
                    answers=answers or {},
                )
            )
    except ApplicationError as exc:
        logger.warning(
            "保费试算失败",
            product_id=product_id,
            error=exc.message,
        )
        return f"保费试算失败：{exc.message}"

    lines = [
        "保费试算成功：",
        f"报价ID：{quote.quote_id}",
        f"产品ID：{quote.product_id}",
        f"方案代码：{quote.plan_code}",
        f"年缴保费：{quote.annual_premium} 元",
        f"缴费频率：{quote.payment_frequency}",
        f"报价有效期至：{quote.expires_at}",
        "保费明细：",
    ]
    for item in quote.breakdown:
        lines.append(f"- {item.name}：{item.premium} 元")
    if quote.warnings:
        lines.append("提示：")
        for warning in quote.warnings:
            lines.append(f"- {warning}")
    return "\n".join(lines)


@tool
async def create_policy(
    runtime: ToolRuntime,
    product_id: int,
    policy_number: str | None = None,
    premium_amount: Decimal | None = None,
    coverage_amount: Decimal | None = None,
    payment_frequency: str | None = None,
) -> str:
    """为当前用户创建一份保单。

    使用时机：用户明确要求投保、生成保单或购买指定保险产品时使用。
    product_id 必须来自 query_candidate_products 或用户已选产品，不能编造；
    policy_number 可选，不传时系统自动生成；不要重复创建同一产品的保单。
    """

    user_id = _get_runtime_user_id(runtime)
    if user_id is None:
        return "创建保单失败：无法识别当前用户，请重新登录后再试。"

    try:
        async with AsyncSessionFactory() as session:
            service = PolicyService(session)
            policy = await service.create_policy(
                user_id=user_id,
                product_id=product_id,
                policy_number=policy_number,
                premium_amount=premium_amount,
                coverage_amount=coverage_amount,
                payment_frequency=payment_frequency,
            )
    except ApplicationError as exc:
        logger.warning("创建保单失败", user_id=user_id, error=exc.message)
        return f"创建保单失败：{exc.message}"

    return _format_policies([policy], title="保单创建成功：")


@tool
async def create_claim(
    runtime: ToolRuntime,
    claim_type: str,
    policy_number: str,
    amount: Decimal | None = None,
    description: str | None = None,
) -> str:
    """为当前用户的保单创建理赔申请。

    使用时机：用户明确要报案、提交理赔申请时使用。
    claim_type 可选值：medical、accident、critical_illness、life；
    policy_number 必须是当前用户已有的保单号；不要编造保单号或报案号。
    """

    user_id = _get_runtime_user_id(runtime)
    if user_id is None:
        return "创建理赔申请失败：无法识别当前用户，请重新登录后再试。"

    try:
        async with AsyncSessionFactory() as session:
            service = ClaimService(session)
            claim = await service.create_claim(
                user_id=user_id,
                claim_type=claim_type,
                policy_number=policy_number,
                amount=amount,
                description=description,
            )
    except ApplicationError as exc:
        logger.warning("创建理赔申请失败", user_id=user_id, error=exc.message)
        return f"创建理赔申请失败：{exc.message}"

    return _format_claims([claim], title="理赔申请创建成功：")


@tool
async def update_claim_progress(
    runtime: ToolRuntime,
    claim_number: str,
    status: str,
    description: str | None = None,
) -> str:
    """更新当前用户指定报案号的理赔进度。

    status 可选值：submitted、reviewing、approved、rejected、paid；
    claim_number 必须是当前用户已有的报案号；不要编造报案号或状态。
    """

    user_id = _get_runtime_user_id(runtime)
    if user_id is None:
        return "更新理赔进度失败：无法识别当前用户，请重新登录后再试。"

    try:
        async with AsyncSessionFactory() as session:
            service = ClaimService(session)
            claim = await service.update_claim_progress(
                user_id=user_id,
                claim_number=claim_number,
                status=status,
                description=description,
            )
    except ApplicationError as exc:
        logger.warning("更新理赔进度失败", user_id=user_id, error=exc.message)
        return f"更新理赔进度失败：{exc.message}"

    return _format_claims([claim], title="理赔进度更新成功：")


@tool
async def submit_claim_materials(
    runtime: ToolRuntime,
    claim_number: str,
    materials: list[str],
) -> str:
    """为当前用户的理赔申请提交理赔材料清单。

    使用时机：用户明确要补充或提交理赔材料时使用。
    materials 为材料名称或说明列表，例如 ["身份证", "住院发票", "出院小结"]；
    claim_number 必须是当前用户已有的报案号，不要编造。
    """

    user_id = _get_runtime_user_id(runtime)
    if user_id is None:
        return "提交理赔材料失败：无法识别当前用户，请重新登录后再试。"

    try:
        async with AsyncSessionFactory() as session:
            service = ClaimService(session)
            claim = await service.submit_claim_materials(
                user_id=user_id,
                claim_number=claim_number,
                materials=materials,
            )
    except ApplicationError as exc:
        logger.warning("提交理赔材料失败", user_id=user_id, error=exc.message)
        return f"提交理赔材料失败：{exc.message}"

    return _format_claims([claim], title="理赔材料提交成功：")


@tool
async def query_claim_guide(
    runtime: ToolRuntime,
    policy_number: str | None = None,
    policy_id: str | None = None,
) -> str:
    """查询当前用户指定保单的理赔指南、所需材料及申请表模板下载地址。

    使用时机：用户咨询理赔流程、需要准备哪些理赔材料、理赔申请表在哪里下载时使用。
    policy_number 或 policy_id 至少提供一个；没有提供时会尝试使用当前用户唯一的生效保单；
    不要编造保单号、材料清单或下载地址。
    """

    user_id = _get_runtime_user_id(runtime)
    if user_id is None:
        return "查询理赔指南失败：无法识别当前用户，请重新登录后再试。"

    normalized_policy_number = policy_number.strip() if policy_number else None
    if normalized_policy_number == "":
        normalized_policy_number = None
    normalized_policy_id = policy_id.strip() if policy_id else None
    if normalized_policy_id == "":
        normalized_policy_id = None

    try:
        async with AsyncSessionFactory() as session:
            repository = PolicyRepository(session)
            policy = None
            if normalized_policy_number:
                policy = await repository.get_by_policy_number(
                    normalized_policy_number,
                    user_id=user_id,
                )
            elif normalized_policy_id:
                try:
                    parsed_policy_id = UUID(normalized_policy_id)
                except ValueError:
                    return "查询理赔指南失败：保单 ID 格式不正确，请提供正确的保单号。"
                row = await repository.get_by_id(parsed_policy_id, user_id=user_id)
                policy = row[0] if row is not None else None
            else:
                rows = await repository.list_by_user(user_id, "active")
                if len(rows) == 1:
                    policy = rows[0][0]
                elif not rows:
                    return "查询理赔指南失败：当前用户暂无生效中的保单，请先确认保单信息。"
                else:
                    return "查询理赔指南需要确认保单，请提供要查询的保单号。"

            if policy is None:
                return "查询理赔指南失败：保单不存在或不属于当前用户，请核对保单号。"

            service = ClaimGuideService(session)
            guide = await service.get_policy_claim_guide(policy.id)
    except ApplicationError as exc:
        logger.warning(
            "查询理赔指南失败",
            user_id=user_id,
            policy_number=normalized_policy_number,
            policy_id=normalized_policy_id,
            error=exc.message,
        )
        return f"查询理赔指南失败：{exc.message}"
    except SQLAlchemyError as exc:
        logger.exception(
            "查询理赔指南数据库异常",
            user_id=user_id,
            policy_number=normalized_policy_number,
            policy_id=normalized_policy_id,
            error=str(exc),
        )
        return "查询理赔指南失败：服务暂时不可用，请稍后重试。"

    return _format_claim_guide(guide, policy.policy_number)


def _format_claim_guide(guide: ClaimGuideResponse, policy_number: str) -> str:
    """将理赔指南组装为模型易读且支持前端链接替换的文本"""

    lines = [
        f"保单理赔指南（保单号：{policy_number}，产品：{guide.product_name}）",
        "理赔步骤：",
    ]
    for index, step in enumerate(guide.steps, start=1):
        lines.append(f"{index}. {step.title}：{step.description}")

    lines.append("所需理赔材料：")
    for material in guide.materials:
        required_text = "必需" if material.required else "可选"
        remark_text = f"，{material.remark}" if material.remark else ""
        lines.append(f"- {material.name}（{required_text}{remark_text}）")

    if guide.notes:
        lines.append("注意事项：")
        for note in guide.notes:
            lines.append(f"- {note}")

    lines.append(
        "理赔申请表模板下载："
        f"[下载理赔申请表]({{{{download_uri}}}})"
    )
    lines.append(f"申请表下载接口：{guide.download_uri}")
    return "\n".join(lines)