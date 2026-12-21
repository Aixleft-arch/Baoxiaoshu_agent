from app.core.exceptions import ApplicationError


class OrderQueryError(ApplicationError):
    """查询订单列表失败"""

    status_code = 500
    code = "ORDER_QUERY_FAILED"
    message = "查询订单列表失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class InvalidOrderItemsError(ApplicationError):
    """订单项与报价单不匹配"""

    status_code = 400
    code = "INVALID_ORDER_ITEMS"
    message = "订单项与报价单列表不匹配"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class InvalidOrderQuoteError(ApplicationError):
    """报价单不存在或与产品不匹配"""

    status_code = 400
    code = "INVALID_ORDER_QUOTE"
    message = "报价单不存在或与产品不匹配"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class OrderIdempotencyConflictError(ApplicationError):
    """幂等键已被占用"""

    status_code = 409
    code = "IDEMPOTENCY_KEY_CONFLICT"
    message = "幂等键已被其他用户使用"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class OrderNotFoundError(ApplicationError):
    """订单不存在或不属于当前用户"""

    status_code = 404
    code = "ORDER_NOT_FOUND"
    message = "订单不存在或不属于当前用户"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class OrderCannotCancelError(ApplicationError):
    """当前订单状态不允许取消"""

    status_code = 400
    code = "ORDER_CANNOT_CANCEL"
    message = "当前订单状态不允许取消"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class OrderCancelError(ApplicationError):
    """取消订单失败"""

    status_code = 500
    code = "ORDER_CANCEL_FAILED"
    message = "取消订单失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)


class OrderCreateError(ApplicationError):
    """创建订单失败"""

    status_code = 500
    code = "ORDER_CREATE_FAILED"
    message = "创建订单失败，请稍后重试"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)
