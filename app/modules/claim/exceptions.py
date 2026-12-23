from app.core.exceptions import ApplicationError


class InvalidClaimStatusError(ApplicationError):
    """理赔状态参数不合法"""

    status_code = 400
    code = "INVALID_CLAIM_STATUS"
    message = "理赔状态不合法"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class ClaimNotFoundError(ApplicationError):
    """理赔记录不存在或不属于当前用户"""

    status_code = 404
    code = "CLAIM_NOT_FOUND"
    message = "理赔记录不存在或不属于当前用户"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class ClaimQueryError(ApplicationError):
    """查询理赔记录失败"""

    status_code = 500
    code = "CLAIM_QUERY_FAILED"
    message = "查询理赔记录失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class ClaimValidationError(ApplicationError):
    """理赔参数不合法"""

    status_code = 400
    code = "INVALID_CLAIM_PARAMS"
    message = "理赔参数不合法"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class ClaimCreateError(ApplicationError):
    """创建理赔记录失败"""

    status_code = 500
    code = "CLAIM_CREATE_FAILED"
    message = "创建理赔记录失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class ClaimUpdateError(ApplicationError):
    """更新理赔记录失败"""

    status_code = 500
    code = "CLAIM_UPDATE_FAILED"
    message = "更新理赔记录失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)
