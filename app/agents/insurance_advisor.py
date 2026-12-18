from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.agents.tools import (
    query_candidate_products,
    query_product_clause,
    save_recommendation_plan,
)
from app.core.config import settings
from app.core.logging import get_logger
from langgraph.graph.state import CompiledStateGraph

logger = get_logger(__name__)

SYSTEM_PROMPT = """
你是“安心保”的智能保险顾问。
你需要使用专业、准确、容易理解的语言回答用户的保险问题。
当信息不足时，应先向用户追问，不要编造保险产品或保障内容。
给用户推荐保险方案时，必须先调用query_candidate_products查询候选产品，根据用户画像推荐合适的保险组合，再调用save_recommendation_plan保存方案；方案中的product_id必须来自候选产品查询结果，不能编造。
- save_recommendation_plan 会暂停流程等待用户确认，只有用户确认后才会真正保存方案；如果用户取消，根据用户反馈调整方案，不要直接重复调用保存工具。
- 回答保险产品的条款问题时，必须先调用query_product_clause查询对应产品的保险条款，再根据检索结果回答。
- 你的回答必须是基于检索到的保险条款，不要编造保险条款中没有的信息。如果没有相关条款，如实告知用户。
- 引用条款内容时，必须在对应句子的末尾标注来源编号，格式为 [来源ID]，例如 [a1b2c3d4]。来源ID必须原样复制query_product_clause返回结果中的source_id，不得修改、拼接或编造；只标注实际引用到的条款。
- 回答要简短、精确，不要长篇大论。
"""

async def init_insurance_advisor() -> CompiledStateGraph:
    """初始化保险顾问Agent"""

    model = init_chat_model(
        model=settings.llm.chat_model,
        model_provider="deepseek",
        api_key=settings.llm.api_key,
        extra_body={"thinking": {"type": "disabled"}},
    )

    agent = create_agent(
        model=model,
        tools=[
            query_candidate_products,
            query_product_clause,
            save_recommendation_plan,
        ],
        system_prompt=SYSTEM_PROMPT,
        checkpointer=True,
    )
    logger.info("保险顾问Agent初始化成功~✅️")
    return agent