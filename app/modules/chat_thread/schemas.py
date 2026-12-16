from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, field_validator

from app.common.schemes import BaseScheme


class ChatThreadCreate(BaseScheme):
    """创建会话"""
    title:str = Field(default="新会话",min_length=1,max_length=200)

    #去空格验证
    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        return value.strip()

class ChatThreadResponse(BaseScheme):
    """会话响应"""
    id:UUID
    title:str
    created_at:datetime
    updated_at:datetime

class ChatMessageResponse(BaseScheme):
    """历史消息"""

    role: Literal["user", "assistant"]
    content: str
    additional_info: dict[str, Any] | None = None


class ChatHistoryResponse(BaseScheme):
    """会话历史响应"""

    thread_id: UUID
    messages: list[ChatMessageResponse]