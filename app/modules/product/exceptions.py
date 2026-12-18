from app.core.exceptions import ApplicationError


class PricingSchemaNotFoundError(ApplicationError):
    """产品没有生效中的试算模板"""

    status_code = 404
    code = "PRICING_SCHEMA_NOT_FOUND"
    message = "Pricing schema not found"

    def __init__(self, message: str | None = None) -> None:
        if message:
            self.message = message
        super().__init__(self.message)
