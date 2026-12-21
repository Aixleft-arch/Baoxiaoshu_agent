from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.infra.database import get_session
from app.modules.auth.exceptions import (
    InactiveUserError,
    InvalidAccessTokenError,
    TokenVerifyError,
)
from app.modules.auth.models import User
from app.modules.auth.repository import AuthRepository

_password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """使用 Argon2 对明文密码进行哈希"""
    return _password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """验证明文密码与密码哈希是否匹配"""
    return _password_hash.verify(plain_password, hashed_password)


def _create_token(user_id: int, token_type: str, expires_delta: timedelta) -> str:
    """生成带类型与过期时间的 JWT"""
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(
        payload,
        settings.auth.jwt_secret_key,
        algorithm=settings.auth.jwt_algorithm,
    )


def create_access_token(user_id: int, expires_minutes: int | None = None) -> str:
    """签发访问令牌"""
    minutes = (
        expires_minutes
        if expires_minutes is not None
        else settings.auth.access_token_expire_minutes
    )
    return _create_token(user_id, "access", timedelta(minutes=minutes))


def create_refresh_token(user_id: int, expires_days: int | None = None) -> str:
    """签发刷新令牌"""
    days = (
        expires_days
        if expires_days is not None
        else settings.auth.refresh_token_expire_days
    )
    return _create_token(user_id, "refresh", timedelta(days=days))


def decode_token(token: str) -> dict[str, Any]:
    """解析并校验 JWT，过期或非法时抛出 jwt.InvalidTokenError 子类"""
    return jwt.decode(
        token,
        settings.auth.jwt_secret_key,
        algorithms=[settings.auth.jwt_algorithm],
    )


_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    session: AsyncSession = Depends(get_session),
) -> User:
    """从 Authorization: Bearer 请求头解析 access token 并返回当前登录用户"""

    if credentials is None or not credentials.credentials.strip():
        raise InvalidAccessTokenError()

    try:
        payload = decode_token(credentials.credentials.strip())
    except jwt.InvalidTokenError as exc:
        raise InvalidAccessTokenError() from exc

    if payload.get("type") != "access":
        raise InvalidAccessTokenError()

    try:
        user_id = int(payload.get("sub"))
    except (TypeError, ValueError) as exc:
        raise InvalidAccessTokenError() from exc

    try:
        user = await AuthRepository(session).get_by_id(user_id)
    except SQLAlchemyError as exc:
        raise TokenVerifyError() from exc

    if user is None:
        raise InvalidAccessTokenError()
    if user.status != "active":
        raise InactiveUserError()

    return user
