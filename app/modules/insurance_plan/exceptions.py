from app.core.exceptions import ApplicationError


class InsurancePlanValidationError(ApplicationError):
    """推荐方案参数校验失败"""

    status_code = 400
    code = "INVALID_INSURANCE_PLAN"
    message = "推荐方案参数不合法"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class InsurancePlanSaveError(ApplicationError):
    """推荐方案保存失败"""

    status_code = 500
    code = "INSURANCE_PLAN_SAVE_FAILED"
    message = "保存推荐方案失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class InsurancePlanNotFoundError(ApplicationError):
    """推荐方案不存在或不属于当前用户"""

    status_code = 404
    code = "INSURANCE_PLAN_NOT_FOUND"
    message = "保险方案不存在或不属于当前用户"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class PlanItemNotFoundError(ApplicationError):
    """方案项不存在或不属于指定方案"""

    status_code = 404
    code = "PLAN_ITEM_NOT_FOUND"
    message = "方案项不存在或不属于指定方案"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class InsurancePlanQueryError(ApplicationError):
    """查询保险方案失败"""

    status_code = 500
    code = "INSURANCE_PLAN_QUERY_FAILED"
    message = "查询保险方案失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)
