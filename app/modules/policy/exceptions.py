from app.core.exceptions import ApplicationError


class InvalidPolicyStatusError(ApplicationError):
    """保单状态参数不合法"""

    status_code = 400
    code = "INVALID_POLICY_STATUS"
    message = "保单状态不合法"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class PolicyNotFoundError(ApplicationError):
    """保单不存在或不属于当前用户"""

    status_code = 404
    code = "POLICY_NOT_FOUND"
    message = "保单不存在或不属于当前用户"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class PolicyQueryError(ApplicationError):
    """查询保单列表失败"""

    status_code = 500
    code = "POLICY_QUERY_FAILED"
    message = "查询保单列表失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class PolicyValidationError(ApplicationError):
    """保单参数不合法"""

    status_code = 400
    code = "INVALID_POLICY_PARAMS"
    message = "保单参数不合法"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class PolicyAlreadyExistsError(ApplicationError):
    """保单号已存在"""

    status_code = 409
    code = "POLICY_ALREADY_EXISTS"
    message = "保单号已存在"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class PolicyCreateError(ApplicationError):
    """创建保单失败"""

    status_code = 500
    code = "POLICY_CREATE_FAILED"
    message = "创建保单失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)
