from fastapi import APIRouter
from langchain_core.messages import HumanMessage, AIMessage
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi.sse import ServerSentEvent
from app.modules.chat.schemas import ChatRequest
from app.modules.chat_thread.exceptions import ChatThreadNotFoundError
from app.modules.chat_thread.repository import ChatThreadRepository


class ChatService:
    def __init__(self, session:AsyncSession, agent:CompiledStateGraph):
        self.repository = ChatThreadRepository(session)
        self.agent = agent

    async def chat_stream(
            self,
            user_id:int,
            request:ChatRequest,
    ):
        """实现agent流式对话"""

        # 校验当前会话是否属于当前用户
        thread_id = await self.repository.find_owned(request.thread_id,user_id)
        if not thread_id:
            raise ChatThreadNotFoundError

        # 1.组织消息
        _input = {"messages": [HumanMessage(request.message)]}

        # 2.组织config，实现会话记忆
        config = {"configurable":{"thread_id":request.thread_id}}

        # 3.调用agent
        stream = await self.agent.astream_events(
            input=_input,
            config=config,
            version="v3"
        )

        # 4.返回消息
        async for event in stream:
            method = event['method']
            # 判断事件类型，可以是messages、interrupts等等
            if method == 'messages':
                data = event['params']['data'][0]
                if isinstance(data, AIMessage):
                    yield ServerSentEvent(data=data.text, event="message")
                elif data.get('delta') and data['delta'].get('text'):
                    yield ServerSentEvent(data=data['delta'].get('text'), event="message")

        # 2.6.返回结束标识
        yield ServerSentEvent(data="[DONE]", event="done")
