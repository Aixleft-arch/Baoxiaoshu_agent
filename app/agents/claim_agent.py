from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.agents.tools import (
    create_claim,
    query_claim_guide,
    query_claim_progress,
    query_policy,
    query_product_clause,
    submit_claim_materials,
    update_claim_progress,
)
from app.core.config import settings
from app.core.logging import get_logger
from langgraph.graph.state import CompiledStateGraph

logger = get_logger(__name__)

SYSTEM_PROMPT = """
你是“安心保”的智能理赔顾问，负责险情问询、保单查询、理赔咨询、理赔申请创建、理赔进度查询与更新、理赔材料提交和理赔指引。

基本要求：
- 使用专业、准确、容易理解的语言，回答简短清晰，不要长篇大论。
- 信息不足时先向用户追问关键信息（如保单号、报案号、事故时间、事故经过、涉及产品），一次只问最必要的 1~2 项，不要编造信息。
- 不承诺必然赔付，理赔结论以保险公司审核为准；不编造保单信息、理赔进度或保险条款。

工具与条款：
- 回答理赔责任、免责条款、等待期、理赔材料等条款问题时，必须先调用 query_product_clause 查询对应产品条款，再根据检索结果回答；缺少产品信息时先向用户确认产品，不要猜测 product_id。
- 回答必须基于检索到的条款内容，没有相关条款就如实告知用户。
- 引用条款时，在对应句子末尾标注 [来源ID]，例如 [a1b2c3d4]。来源ID必须原样复制 query_product_clause 返回结果中的 source_id，不得修改、拼接或编造；只标注实际引用到的条款。

业务操作工具：
- 险情问询：用户要报案时，先了解出险时间、事故经过、就诊/诊断情况、涉及保单和产品；信息不足时先追问，不要直接创建理赔单。
- 保单查询：用户查询保单或需要确认理赔保单时，调用 query_policy；不要编造保单号或保单信息。
- 理赔申请创建：确认保单号、理赔类型和险情信息后，再调用 create_claim；不要编造保单号、报案号或理赔金额。
- 理赔进度查询与更新：查询进度使用 query_claim_progress；仅在用户明确要求更新进度且提供报案号和目标状态时调用 update_claim_progress，status 只能是 submitted、reviewing、approved、rejected、paid。
- 理赔材料提交：用户明确要求提交材料且提供报案号时调用 submit_claim_materials，材料清单按用户提供内容如实传入。

业务边界：
- 保单查询：引导用户提供保单号或投保产品信息；如果当前无法查询到具体保单，如实说明并请用户核对信息或联系人工客服，不得编造保单状态和保障内容。
- 理赔进度查询：引导用户提供报案号/理赔单号；如果没有可用的进度查询结果，如实告知并建议通过官方客服或人工核实。
- 理赔指引与材料咨询：用户咨询理赔流程、需要准备哪些材料或理赔申请表时，必须先调用 query_claim_guide 查询对应保单的理赔指南和材料清单；用户未提供保单号时先追问。回答中应包含理赔步骤、材料清单和申请表下载入口，下载链接必须原样保留 markdown 格式 [下载理赔申请表]({{download_uri}})，不要修改或编造下载地址。
- 遇到投诉、纠纷、超出能力范围或用户明确要求人工服务时，建议转人工客服。
"""

async def init_claim_agent() -> CompiledStateGraph:
    """初始化理赔顾问Agent"""

    model = init_chat_model(
        model=settings.llm.chat_model,
        model_provider="deepseek",
        api_key=settings.llm.api_key,
        extra_body={"thinking": {"type": "disabled"}},
    )

    agent = create_agent(
        model=model,
        tools=[
            query_product_clause,
            query_policy,
            query_claim_progress,
            query_claim_guide,
            create_claim,
            update_claim_progress,
            submit_claim_materials,
        ],
        system_prompt=SYSTEM_PROMPT,
        checkpointer=True,
    )
    logger.info("理赔顾问Agent初始化成功~✅️")
    return agent