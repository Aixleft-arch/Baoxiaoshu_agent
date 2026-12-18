from app.core.exceptions import ApplicationError


class InvalidPricingParamsError(ApplicationError):
    """保费试算请求参数不合法"""

    status_code = 400
    code = "INVALID_PRICING_PARAMS"
    message = "Invalid pricing params"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class MissingPricingParamsError(ApplicationError):
    """缺少模板要求的试算参数"""

    status_code = 400
    code = "MISSING_PRICING_PARAMS"
    message = "Missing required pricing params"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class PricingBindingNotFoundError(ApplicationError):
    """产品没有生效中的试算绑定"""

    status_code = 404
    code = "PRICING_BINDING_NOT_FOUND"
    message = "Pricing binding not found"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class PricingCalculateError(ApplicationError):
    """保费试算执行失败"""

    status_code = 500
    code = "PRICING_CALCULATE_FAILED"
    message = "Pricing calculation failed"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)
