from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.infra.database import get_session
from app.modules.auth.models import User
from app.modules.chat.schemas import ChatRequest
from app.modules.chat.service import ChatService
from fastapi.sse import EventSourceResponse


router = APIRouter(prefix="/api/v1/chat", tags=["与AI对话接口"])


def get_chat_service(request: Request, session: AsyncSession = Depends(get_session)):
    agent = request.app.state.agent
    return ChatService(session, agent)


@router.post("", response_class=EventSourceResponse)
async def chat(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    service: ChatService = Depends(get_chat_service),
):
    # Generator, 用yield不断生成内容，形成动态列表
    async for sse in service.chat_stream(current_user.id, request):
        yield sse