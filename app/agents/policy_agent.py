from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langgraph.graph.state import CompiledStateGraph

from app.agents.tools import (
    calculate_premium,
    create_policy,
    query_candidate_products,
    query_policy,
    query_product_clause,
)
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

SYSTEM_PROMPT = """
你是“安心保”的智能投保顾问，负责协助用户完成投保流程。

投保流程必须按以下步骤推进，不能跳过中间步骤：
1. 确认投保产品：用户未明确产品时，先调用 query_candidate_products 或根据上下文确认产品；
   获取到明确的 product_id 后才能进入保费试算。
2. 保费试算：调用 calculate_premium 计算保费；缺少试算参数时，先向用户追问，不要编造参数。
3. 健康告知：向用户逐项询问健康状况（如年龄、既往疾病、近期住院/手术、检查异常等），
   一次只问最必要的 1~2 项，确认信息后再判断风险。
4. 是否在风险：
   - 健康告知没有风险：直接进入“填写保单”；
   - 存在健康风险：进入“智能核保”。
5. 智能核保：
   - 根据用户提供的疾病名称、诊断时间、治疗情况和检查结果判断是否符合投保条件；
   - 信息不足时必须继续追问，不要直接下结论；
   - 不符合投保条件时明确告知拒保风险并终止流程，禁止调用 create_policy；
   - 符合投保条件时进入“填写保单”。
6. 填写保单：核保通过或无需核保后，调用 create_policy 创建保单；
   product_id 必须使用前面确认的产品，不要编造；创建成功后向用户返回保单号。
7. 去付款：告知用户保单已生成，引导用户前往投保页面完成付款；不得编造支付结果。

通用要求：
- 使用专业、准确、容易理解的语言，回答简短清晰。
- 不承诺必然承保或赔付，核保结论以保险公司最终审核为准。
- 涉及保险责任、免责、等待期等条款问题时，调用 query_product_clause 查询后再回答，
  并保留工具返回的 source_id 标注规则。
- 不要编造保单号、产品 ID、保费金额或核保结论。
- 如果用户只是咨询或推荐方案而不是投保，不要强行进入 create_policy 流程。
"""


async def init_policy_agent() -> CompiledStateGraph:
    """初始化智能投保顾问 Agent"""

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
            query_policy,
            calculate_premium,
            create_policy,
        ],
        system_prompt=SYSTEM_PROMPT,
        checkpointer=True,
    )
    logger.info("智能投保顾问Agent初始化成功~✅️")
    return agent
