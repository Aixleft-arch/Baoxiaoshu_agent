from app.core.exceptions import ApplicationError


class UserAlreadyExistsError(ApplicationError):
    """用户名或邮箱已被注册"""

    status_code = 409
    code = "USER_ALREADY_EXISTS"
    message = "用户名或邮箱已被注册"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class UserRegistrationError(ApplicationError):
    """用户注册失败"""

    status_code = 500
    code = "USER_REGISTRATION_FAILED"
    message = "用户注册失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class InvalidCredentialsError(ApplicationError):
    """用户名或密码错误"""

    status_code = 401
    code = "INVALID_CREDENTIALS"
    message = "用户名或密码错误"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class UserLoginError(ApplicationError):
    """用户登录失败"""

    status_code = 500
    code = "USER_LOGIN_FAILED"
    message = "用户登录失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class InvalidRefreshTokenError(ApplicationError):
    """Refresh Token 缺失、无效或已过期"""

    status_code = 401
    code = "INVALID_REFRESH_TOKEN"
    message = "Refresh Token 缺失、无效或已过期"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class UserNotFoundError(ApplicationError):
    """Refresh Token 对应用户不存在"""

    status_code = 404
    code = "USER_NOT_FOUND"
    message = "Refresh Token 对应用户不存在"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class InactiveUserError(ApplicationError):
    """用户已被停用"""

    status_code = 400
    code = "INACTIVE_USER"
    message = "用户已被停用"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class TokenRefreshError(ApplicationError):
    """刷新访问令牌失败"""

    status_code = 500
    code = "TOKEN_REFRESH_FAILED"
    message = "刷新访问令牌失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class InvalidAccessTokenError(ApplicationError):
    """Access Token 缺失、无效或已过期"""

    status_code = 401
    code = "INVALID_ACCESS_TOKEN"
    message = "Access Token 缺失、无效或已过期"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class TokenVerifyError(ApplicationError):
    """登录状态校验失败"""

    status_code = 500
    code = "TOKEN_VERIFY_FAILED"
    message = "登录状态校验失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)
