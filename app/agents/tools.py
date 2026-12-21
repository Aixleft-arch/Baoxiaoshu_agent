from decimal import Decimal
from fastapi.encoders import jsonable_encoder
from app.infra.database import AsyncSessionFactory
from app.modules.product.models import Product
from app.modules.product.schemas import ProductResponse
from app.modules.product.service import ProductService
from typing import Any

from langchain.tools import ToolRuntime, tool
from langgraph.config import get_stream_writer
from langgraph.types import interrupt

from app.core.exceptions import ApplicationError
from app.core.logging import get_logger
from app.modules.insurance_plan.schemas import (
    SaveRecommendationPlanInput,
    SavedInsurancePlan,
)
from app.modules.insurance_plan.service import InsurancePlanService

logger = get_logger(__name__)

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
    policy_number: str | None = None, 
    limit: int = 5
    ):
    """查询保险单详情"""


@tool
async def query_claim_progress(
    claim_number: str | None = None,
    policy_number: str | None = None,
    limit: int = 5,
):
    """查询理赔进度"""