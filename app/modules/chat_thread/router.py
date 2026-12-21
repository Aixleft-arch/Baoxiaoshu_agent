from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.infra.database import get_session
from app.modules.auth.models import User
from app.modules.chat_thread.schemas import ChatThreadCreate, ChatThreadResponse, ChatHistoryResponse
from app.modules.chat_thread.service import ChatThreadService

router = APIRouter(prefix="/api/v1/chat-threads", tags=["会话管理"])


async def get_service(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    return ChatThreadService(agent=request.app.state.agent, session=session)


@router.post("", response_model=ChatThreadResponse)
async def create_chat_thread(
    request: ChatThreadCreate,
    current_user: User = Depends(get_current_user),
    service: ChatThreadService = Depends(get_service),
) -> ChatThreadResponse:
    """创建会话"""
    return await service.add(user_id=current_user.id, title=request.title)


@router.get("", response_model=list[ChatThreadResponse])
async def list_chat_threads(
    current_user: User = Depends(get_current_user),
    service: ChatThreadService = Depends(get_service),
) -> list[ChatThreadResponse]:
    """查询会话列表"""
    return await service.list_by_user(current_user.id)


@router.patch("/{thread_id}", response_model=ChatThreadResponse)
async def rename(
    thread_id: UUID,
    request: ChatThreadCreate,
    current_user: User = Depends(get_current_user),
    service: ChatThreadService = Depends(get_service),
) -> ChatThreadResponse:
    """重命名会话"""
    return await service.rename(thread_id=thread_id, user_id=current_user.id, title=request.title)


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat_thread(
    thread_id: UUID,
    current_user: User = Depends(get_current_user),
    service: ChatThreadService = Depends(get_service),
) -> Response:
    await service.delete(thread_id=thread_id, user_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{thread_id}/messages", response_model=ChatHistoryResponse)
async def get_chat_history(
    thread_id: UUID,
    current_user: User = Depends(get_current_user),
    service: ChatThreadService = Depends(get_service),
) -> ChatHistoryResponse:
    return await service.get_history(thread_id, current_user.id)
