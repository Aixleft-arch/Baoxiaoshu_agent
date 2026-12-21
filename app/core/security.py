from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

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
