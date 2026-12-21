from contextlib import asynccontextmanager


from app.core.exceptions import ApplicationError
from app.core.logging import configure_logging,get_logger
from app.core.config import settings
from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse
import sys


configure_logging(settings.logging.level)
logger = get_logger(__name__)

#初始化生命周期钩子
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"【{settings.app.name}】应用启动中...")

    from app.infra.database import check_database, close_database
    from app.infra.checkpointer import (
        close_checkpointer,
        init_checkpointer,
    )
    
    from app.agents.orchestrator import init_insurance_orchestrator
    from app.rag import close_rag 

    try:
        # 1.检查业务数据库连接
        await check_database()
        # 2.初始化Checkpointer
        checkpointer = await init_checkpointer()
        # 3.初始化保险顾问Agent
        app.state.agent = await init_insurance_orchestrator(checkpointer)
        yield

    finally:
        logger.info("应用关闭中... ")
        # 关闭RAG组件
        close_rag()
        # 关闭Checkpointer连接池
        await close_checkpointer()
        # 关闭SQLAlchemy连接池
        await close_database()




app = FastAPI(
  title = settings.app.name,
  debug = settings.app.debug,
  lifespan=lifespan
)

from app.modules.chat_thread.router import router as chat_thread_router
from app.modules.product.router import router as product_router
from app.modules.chat.router import router as chat_router
from app.modules.premium.router import router as premium_router
from app.modules.insurance_plan.router import router as insurance_plan_router
from app.modules.auth.router import router as auth_router
from app.modules.policy.router import router as policy_router
from app.modules.claim.router import router as claim_router
from app.modules.claim_guide.router import router as claim_guide_router
from app.modules.order.router import router as order_router

app.include_router(product_router)
app.include_router(chat_thread_router)
app.include_router(chat_router)
app.include_router(premium_router)
app.include_router(insurance_plan_router)
app.include_router(auth_router)
app.include_router(policy_router)
app.include_router(claim_router)
app.include_router(claim_guide_router)
app.include_router(order_router)

#全局异常处理
@app.exception_handler(ApplicationError)
async def handle_exception(
    request: Request,
    exc: ApplicationError, # 捕获到的异常（这里用自定义异常基类捕获，所有业务异常都会匹配到）
) -> JSONResponse:
    return JSONResponse(
        status_code = exc.status_code, # 异常中自带status
        content={
            "code": exc.code,        # 异常中自带code
            "message": exc.message,  # 异常中自带message
        },
    )

@app.get("/healthy",summary="检查服务是否健康")
async def healthy() -> dict[str,str]:
    logger.info("检查服务是否健康")
    return {"status": "ok"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app", 
        host=settings.app.host,
        port=settings.app.port,
        reload=False,
        loop="asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto",
        )