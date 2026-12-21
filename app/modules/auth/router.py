from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.auth.schemas import (
    LoginRequest,
    LogoutRequest,
    LogoutResponse,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
)
from app.modules.auth.service import AuthService

router = APIRouter(prefix="/api/v1/auth", tags=["认证"])


def get_auth_service(session: AsyncSession = Depends(get_session)):
    yield AuthService(session)


@router.post("/register", response_model=RegisterResponse)
async def register(
    request: RegisterRequest,
    service: AuthService = Depends(get_auth_service),
) -> RegisterResponse:
    """用户注册"""
    return await service.register(request)


@router.post("/login", response_model=RegisterResponse)
async def login(
    request: LoginRequest,
    service: AuthService = Depends(get_auth_service),
) -> RegisterResponse:
    """用户登录"""
    return await service.login(request)

@router.post("/refresh", response_model=RegisterResponse)
async def refresh(
    request: RefreshRequest | None = None,
    service: AuthService = Depends(get_auth_service),
) -> RegisterResponse:
    """刷新访问令牌"""
    return await service.refresh(request)

@router.post("/logout", response_model=LogoutResponse)
async def logout(
    request: LogoutRequest,
    service: AuthService = Depends(get_auth_service),
) -> LogoutResponse:
    """用户退出登录"""
    return await service.logout(request)
