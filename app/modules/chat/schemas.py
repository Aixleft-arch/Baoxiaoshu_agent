from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class ChatRequest(BaseModel):
    """基础对话请求，支持发送消息或提交人工确认结果"""

    thread_id: UUID
    message: str | None = Field(default=None, min_length=1)
    decision: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_payload(self) -> "ChatRequest":
        if (self.message is None) == (self.decision is None):
            raise ValueError("message 和 decision 必须且只能提供一个")
        return self