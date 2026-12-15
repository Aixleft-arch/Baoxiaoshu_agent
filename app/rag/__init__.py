from langchain_community.embeddings import DashScopeEmbeddings
from langchain_milvus import BM25BuiltInFunction, Milvus


from app.core.config import settings
from app.rag.pipeline import RAGPipeline
from app.rag.retriever import ParentChunkRetriever
from app.core.logging import get_logger

logger = get_logger(__name__)

# 1.初始化向量模型
class BatchedDashScopeEmbeddings(DashScopeEmbeddings):
    """包装 DashScopeEmbeddings，自动将 embed_documents 的输入分批到 10 条以内"""
    def embed_documents(self, texts):
        batch_size = 10
        result = []
        for i in range(0, len(texts), batch_size):
            batch_texts = texts[i:i + batch_size]
            batch_vectors = super().embed_documents(batch_texts)
            result.extend(batch_vectors)
        return result
    
_embeddings = BatchedDashScopeEmbeddings(
    model="qwen3.7-text-embedding-flash",
    dashscope_api_key = settings.llm.dashscope_api_key,
)

# 2.初始化VectorStore
_vector_store = Milvus(
    embedding_function=_embeddings,
    collection_name="insurance_collection",
    builtin_function=BM25BuiltInFunction(
        analyzer_params={"type": "chinese"}
    ),
    vector_field=["dense", "sparse"],
    connection_args={"uri": settings.rag.milvus_url},
    auto_id=True,
)

# 3.创建模块级Pipeline和Retriever
pipeline = RAGPipeline(_vector_store)
retriever = ParentChunkRetriever(_vector_store)


def close_rag() -> None:
    """关闭RAG组件"""
    pipeline.close()
    _vector_store.client.close()
    logger.info("RAG组件关闭完成")

# 控制导包 import * 时只能导入以下对象
__all__ = ['pipeline', 'retriever', 'close_rag']