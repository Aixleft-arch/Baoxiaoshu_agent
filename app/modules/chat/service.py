from langgraph.stream import CustomTransformer
from fastapi import APIRouter
from langchain_core.messages import HumanMessage, AIMessage
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi.sse import ServerSentEvent
from app.modules.chat.schemas import ChatRequest
from app.modules.chat_thread.exceptions import ChatThreadNotFoundError
from app.modules.chat_thread.repository import ChatThreadRepository
from app.agents.schemas import AdditionalInfo


def merge_source_info(
    left: AdditionalInfo,
    right: AdditionalInfo,
) -> AdditionalInfo:
    """合并同一轮回答的引用信息，sources 按 source_id 去重累加"""
    if not left:
        return dict(right)
    if not right:
        return dict(left)

    merged = {**left, **right}
    if "sources" in left or "sources" in right:
        sources = list(left.get("sources", []))
        seen = {
            source.get("source_id")
            for source in sources
            if isinstance(source, dict)
        }
        for source in right.get("sources", []):
            source_id = source.get("source_id") if isinstance(source, dict) else None
            if source_id is not None and source_id in seen:
                continue
            sources.append(source)
            if source_id is not None:
                seen.add(source_id)
        merged["sources"] = sources
    return merged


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
            version="v3",
            transformers=[CustomTransformer],
        ) # type: ignore

        # 2.2.1.记录AIMessage的ID和引用信息
        final_message_id: str | None = None
        additional_info: AdditionalInfo = {}


        # 4.返回消息
        async for event in stream:
            method = event['method']
            # 判断事件类型，可以是messages、interrupts等等
            if method == 'messages':
                data = event['params']['data'][0]
                if isinstance(data, AIMessage):
                    if data.id:
                        final_message_id = data.id
                    yield ServerSentEvent(data=data.text, event="message")
                elif isinstance(data, dict):
                    delta = data.get('delta')
                    if isinstance(delta, dict) and delta.get('text'):
                        yield ServerSentEvent(data=delta['text'], event="message")
                    elif (
                        data.get('event') == 'message-start'
                        and data.get('role') == 'ai'
                        and data.get('id')
                    ):
                        # 记录最终AI消息的id，后面用于绑定本轮引用信息
                        final_message_id = data['id']
            elif method == 'custom':
                data = event["params"]["data"]
                if isinstance(data, dict) and data.get("type") == "additional_info":
                    payload = data.get("data")
                    if isinstance(payload, dict):
                        previous_count = len(additional_info.get("sources", []))
                        additional_info = merge_source_info(
                            additional_info,
                            payload,
                        )
                        # 前端按事件追加引用，这里只推送本次新增的 sources
                        new_sources = additional_info.get("sources", [])[previous_count:]
                        if new_sources:
                            yield ServerSentEvent(
                                data={"sources": new_sources},
                                event="additional_info",
                            )

        if final_message_id and additional_info:
            # 将additional_info更新到state中
            await self.agent.aupdate_state(
                config,
                {"additional_info": {final_message_id: additional_info}}
            )

        # 2.6.返回结束标识
        yield ServerSentEvent(data="[DONE]", event="done")
