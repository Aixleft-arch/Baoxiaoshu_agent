from uuid import UUID

from langchain_core.messages import HumanMessage, AIMessage
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.chat_thread.models import ChatThread
from app.modules.chat_thread.repository import ChatThreadRepository
from .exceptions import ChatThreadNotFoundError
from .schemas import ChatHistoryResponse, ChatMessageResponse


class ChatThreadService:
    def __init__(
            self,
            session:AsyncSession,
            agent:CompiledStateGraph
    ):
        self.session = session
        self.repository = ChatThreadRepository(session)
        self.agent = agent


    async def add(self, user_id: int, title: str) -> ChatThread:
        try:
            chat_thread = ChatThread(user_id=user_id, title=title)
            await self.repository.add(chat_thread)
            await self.session.commit()
            await self.session.refresh(chat_thread)
            return chat_thread
        except Exception:
            await self.session.rollback()
            raise

    async def list_by_user(self, user_id: int) -> list[ChatThread]:
        return await self.repository.list_by_user(user_id)

    async def rename(
        self,
        thread_id: UUID,
        user_id: int,
        title: str,
    ) -> ChatThread:
        try:
            # 1、查询会话，校验会话是否属于当前用户
            thread = await self.repository.find_owned(thread_id=thread_id, user_id=user_id)

            # 2、为 None，说明不存在，或者不属于当前用户，抛出异常
            if not thread:
                raise ChatThreadNotFoundError

            # 3、查询后直接修改字段，触发数据库更新
            thread.title = title
            await self.session.commit()

            # 4、刷新数据，重新从数据库中查出最新值
            await self.session.refresh(thread)
            return thread
        except Exception:
            await self.session.rollback()
            raise

    async def delete(
        self,
        thread_id: UUID,
        user_id: int,
    ) -> None:
        try:
            chat_thread = await self.repository.find_owned(
                thread_id=thread_id,
                user_id=user_id,
            )
            if not chat_thread:
                raise ChatThreadNotFoundError

            await self.agent.checkpointer.adelete_thread(str(thread_id))
            await self.repository.delete(chat_thread)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise


    async def get_history(
            self,
            thread_id:UUID,
            user_id:int
    ) -> ChatHistoryResponse:
        # 1.校验会话归属
        chat_thread = await self.repository.find_owned(thread_id = thread_id,user_id = user_id)

        if not chat_thread:
            raise ChatThreadNotFoundError

        # 2.读取Agent最新状态
        config = {"configurable":{"thread_id":str(thread_id)}}
        snapshot = await self.agent.aget_state(config)
        additional_infos = snapshot.values.get("additional_info", {})
        # 3.封装历史消息
        messages = []
        for message in snapshot.values.get('messages',[]):

            if isinstance(message,HumanMessage):
                role = "user"
            elif isinstance(message,AIMessage):
                role = "assistant"
            else:
                continue

            if message.text:
                messages.append(ChatMessageResponse(
                    role = role,
                    content = message.text,
                    additional_info=additional_infos.get(message.id),)
                    )

        return ChatHistoryResponse(
            thread_id = thread_id,
            messages = messages
        )

