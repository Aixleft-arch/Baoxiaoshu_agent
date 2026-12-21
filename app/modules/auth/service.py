import jwt
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.modules.auth.exceptions import (
    InactiveUserError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    TokenRefreshError,
    UserAlreadyExistsError,
    UserLoginError,
    UserNotFoundError,
    UserRegistrationError,
)
from app.modules.auth.models import User
from app.modules.auth.repository import AuthRepository
from app.modules.auth.schemas import (
    LoginRequest,
    LogoutRequest,
    LogoutResponse,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    RegisterUser,
)

logger = get_logger(__name__)


class AuthService:
    """认证业务逻辑层"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = AuthRepository(session)

    async def register(self, request: RegisterRequest) -> RegisterResponse:
        """注册新用户，成功后将用户写入数据库并签发访问令牌"""

        try:
            async with self.session.begin():
                if await self.repository.get_by_username(request.username):
                    raise UserAlreadyExistsError("用户名已存在")
                if await self.repository.get_by_email(request.email):
                    raise UserAlreadyExistsError("邮箱已被注册")

                user = User(
                    username=request.username,
                    email=request.email,
                    password_hash=hash_password(request.password),
                    display_name=None,
                )
                await self.repository.add(user)
                # 先 flush 获取自增主键，再用于签发令牌
                await self.session.flush()
        except UserAlreadyExistsError:
            raise
        except IntegrityError as exc:
            # 并发注册时唯一约束冲突
            raise UserAlreadyExistsError() from exc
        except SQLAlchemyError as exc:
            logger.exception(
                "用户注册失败",
                username=request.username,
                error=str(exc),
            )
            raise UserRegistrationError() from exc

        logger.info("用户注册成功", user_id=user.id, username=user.username)
        return self._build_auth_response(user)

    async def login(self, request: LoginRequest) -> RegisterResponse:
        """校验用户名与密码，成功后签发访问令牌"""

        try:
            user = await self.repository.get_by_username(request.username)
        except SQLAlchemyError as exc:
            logger.exception(
                "用户登录查询失败",
                username=request.username,
                error=str(exc),
            )
            raise UserLoginError() from exc

        if user is None or not verify_password(request.password, user.password_hash):
            raise InvalidCredentialsError()

        logger.info("用户登录成功", user_id=user.id, username=user.username)
        return self._build_auth_response(user)

    async def refresh(self, request: RefreshRequest | None) -> RegisterResponse:
        """校验 Refresh Token 并签发新的访问令牌"""

        token = (request.refresh_token or "").strip() if request else ""
        if not token:
            raise InvalidRefreshTokenError()

        try:
            payload = decode_token(token)
        except jwt.InvalidTokenError as exc:
            raise InvalidRefreshTokenError() from exc

        if payload.get("type") != "refresh":
            raise InvalidRefreshTokenError()

        try:
            user_id = int(payload.get("sub"))
        except (TypeError, ValueError) as exc:
            raise InvalidRefreshTokenError() from exc

        try:
            user = await self.repository.get_by_id(user_id)
        except SQLAlchemyError as exc:
            logger.exception(
                "刷新令牌查询用户失败",
                user_id=user_id,
                error=str(exc),
            )
            raise TokenRefreshError() from exc

        if user is None:
            raise UserNotFoundError()
        if user.status != "active":
            raise InactiveUserError()

        logger.info("刷新访问令牌成功", user_id=user.id, username=user.username)
        return self._build_auth_response(user)

    def _build_auth_response(self, user: User) -> RegisterResponse:
        """组装认证成功响应：签发访问令牌并附带用户信息"""

        return RegisterResponse(
            access_token=create_access_token(user.id),
            user=RegisterUser(
                id=user.id,
                username=user.username,
                email=user.email,
                display_name=user.display_name,
            ),
        )

    async def logout(self, request: LogoutRequest) -> LogoutResponse:
        """退出登录，客户端需自行丢弃本地保存的令牌"""

        token = (request.refresh_token or "").strip()
        if token:
            try:
                payload = decode_token(token)
                logger.info(
                    "用户退出登录",
                    user_id=payload.get("sub"),
                    token_type=payload.get("type"),
                )
            except jwt.InvalidTokenError:
                # 无效或已过期的令牌同样视为已退出，保证退出接口幂等
                pass

        return LogoutResponse(ok=True)
