from app.core.exceptions import ApplicationError


class ClaimGuidePolicyNotFoundError(ApplicationError):
    """保单不存在"""

    status_code = 404
    code = "POLICY_NOT_FOUND"
    message = "保单不存在"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class ClaimGuideQueryError(ApplicationError):
    """查询理赔指南失败"""

    status_code = 500
    code = "CLAIM_GUIDE_QUERY_FAILED"
    message = "查询理赔指南失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)
