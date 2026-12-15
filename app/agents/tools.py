from decimal import Decimal
from fastapi.encoders import jsonable_encoder
from app.infra.database import AsyncSessionFactory
from app.modules.product.models import Product
from app.modules.product.schemas import ProductResponse
from app.modules.product.service import ProductService
from langchain.tools import tool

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

    return "\n\n".join(
        f"章节：{' > '.join(chunk.section_path)}\n"
        f"内容：{chunk.content}"
        for chunk in chunks
    )