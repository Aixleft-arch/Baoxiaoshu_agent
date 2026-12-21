from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.common.schemes import BaseScheme


class RegisterRequest(BaseModel):
    """用户注册请求参数"""

    username: str = Field(..., min_length=1, max_length=80, description="用户名")
    email: str = Field(..., min_length=1, max_length=160, description="邮箱")
    password: str = Field(..., min_length=6, max_length=128, description="密码")

    @field_validator("username", mode="before")
    @classmethod
    def normalize_username(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        local, _, domain = value.partition("@")
        if not local or not domain or "." not in domain or " " in value:
            raise ValueError("邮箱格式不正确")
        return value




class RefreshRequest(BaseModel):
    """刷新访问令牌请求参数"""

    refresh_token: str | None = Field(default=None, description="刷新令牌")


class RegisterUser(BaseScheme):
    """注册接口返回的用户信息"""

    id: int = Field(..., description="用户 ID")
    username: str = Field(..., description="用户名")
    email: str = Field(..., description="邮箱")
    display_name: str | None = Field(default=None, description="展示名称")


class RegisterResponse(BaseScheme):
    """用户注册响应结果"""

    access_token: str = Field(..., description="访问令牌")
    token_type: str = Field(default="Bearer", description="令牌类型，默认 Bearer")
    user: RegisterUser = Field(..., description="注册成功的用户信息")



class LoginRequest(BaseScheme):
    """用户登录请求参数"""

    username: str = Field(..., min_length=1, max_length=80, description="用户名")
    password: str = Field(..., min_length=6, max_length=128, description="密码")

    @field_validator("username", mode="before")
    @classmethod
    def normalize_username(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class LogoutRequest(BaseModel):
    """用户退出登录请求参数"""

    refresh_token: str | None = Field(default=None, description="刷新令牌")


class LogoutResponse(BaseScheme):
    """用户退出登录响应参数"""

    ok: bool = Field(..., description="是否退出成功")