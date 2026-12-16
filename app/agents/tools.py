from decimal import Decimal
from fastapi.encoders import jsonable_encoder
from app.infra.database import AsyncSessionFactory
from app.modules.product.models import Product
from app.modules.product.schemas import ProductResponse
from app.modules.product.service import ProductService
from langchain.tools import tool
from langgraph.config import get_stream_writer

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