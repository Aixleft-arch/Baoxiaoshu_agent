from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.premium.exceptions import (
    InvalidPricingParamsError,
    MissingPricingParamsError,
    PricingBindingNotFoundError,
    PricingCalculateError,
)
from app.modules.premium.models import PremiumQuote, ProductPricingBinding
from app.modules.premium.repository import PremiumRepository
from app.modules.premium.schemas import (
    PremiumBreakdownItem,
    PremiumCalculateRequest,
    PremiumCalculateResponse,
)
from app.modules.product.exceptions import PricingSchemaNotFoundError

logger = get_logger(__name__)

DEFAULT_SCENARIO = "premium_by_coverage"
DEFAULT_PLAN_CODE = "basic"
PAYMENT_FREQUENCY = "annual"
MOCK_PRICING_MODE = "mock_adapter"
QUOTE_EXPIRE_MINUTES = 30

# 通用系数配置：(mock_config 中的系数键, answers 中的答案键, 明细项编码, 明细项名称)
FACTOR_SPECS = (
    ("gender_factor", "insured.gender", "gender_factor", "性别系数"),
    ("social_security_factor", "insured.social_security", "social_security_factor", "社保系数"),
    ("deductible_factor", "coverage.deductible", "deductible_factor", "免赔额系数"),
    ("occupation_factor", "insured.occupation_class", "occupation_factor", "职业系数"),
)


class PremiumService:
    """保费试算业务逻辑层"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = PremiumRepository(session)

    async def calculate(
        self,
        request: PremiumCalculateRequest,
    ) -> PremiumCalculateResponse:
        """执行 mock 保费试算并保存报价记录"""

        product_id = self._validate_request(request)
        scenario = request.scenario or DEFAULT_SCENARIO

        try:
            async with self.session.begin():
                binding = await self.repository.query_active_binding(
                    product_id=product_id,
                    scenario=scenario,
                )
                if binding is None:
                    raise PricingBindingNotFoundError()

                schema = await self.repository.query_schema_by_id(
                    binding.pricing_schema_id
                )
                if schema is None or schema.status != "active":
                    raise PricingSchemaNotFoundError()

                adapter = await self.repository.query_adapter_by_id(
                    binding.adapter_id
                )
                if adapter is None or adapter.status != "active":
                    raise PricingBindingNotFoundError()
                if adapter.adapter_type != "mock":
                    raise PricingCalculateError(
                        f"unsupported adapter type: {adapter.adapter_type}"
                    )

                answers = self._normalize_answers(request.answers)
                self._validate_answers(schema.schema_json or {}, answers)

                plan_code = str(answers.get("plan_code") or DEFAULT_PLAN_CODE)
                annual_premium, breakdown, warnings = self._calculate_mock_premium(
                    binding=binding,
                    answers=answers,
                )

                quote_id = uuid4()
                expires_at = datetime.now(timezone.utc) + timedelta(
                    minutes=QUOTE_EXPIRE_MINUTES
                )
                response = PremiumCalculateResponse(
                    quote_id=str(quote_id),
                    product_id=product_id,
                    plan_code=plan_code,
                    pricing_mode=MOCK_PRICING_MODE,
                    annual_premium=self._format_money(annual_premium),
                    payment_frequency=PAYMENT_FREQUENCY,
                    breakdown=breakdown,
                    warnings=warnings,
                    expires_at=expires_at.isoformat(),
                )

                quote = PremiumQuote(
                    id=quote_id,
                    user_id=None,
                    product_id=product_id,
                    request_params=request.model_dump(),
                    result=response.model_dump(),
                    total_premium=annual_premium,
                    pricing_mode=MOCK_PRICING_MODE,
                    expires_at=expires_at,
                    pricing_schema_id=schema.id,
                    schema_version=schema.schema_version,
                    adapter_id=adapter.id,
                    answers=answers,
                    external_request=self._build_external_request(binding, answers),
                    external_response={
                        "annual_premium": response.annual_premium,
                        "plan_code": plan_code,
                        "breakdown": [item.model_dump() for item in breakdown],
                    },
                )
                await self.repository.add_quote(quote)
                await self.session.flush()
        except (
            InvalidPricingParamsError,
            MissingPricingParamsError,
            PricingBindingNotFoundError,
            PricingSchemaNotFoundError,
            PricingCalculateError,
        ):
            raise
        except SQLAlchemyError as exc:
            logger.exception(
                "保费试算失败",
                product_id=product_id,
                error=str(exc),
            )
            raise PricingCalculateError() from exc

        logger.info(
            "保费试算成功",
            quote_id=response.quote_id,
            product_id=response.product_id,
            annual_premium=response.annual_premium,
        )
        return response

    def _validate_request(self, request: PremiumCalculateRequest) -> int:
        if request.product_id is None:
            raise InvalidPricingParamsError("product_id is required")
        if isinstance(request.product_id, bool) or request.product_id <= 0:
            raise InvalidPricingParamsError("product_id must be a positive integer")
        return request.product_id

    def _normalize_answers(
        self,
        answers: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """补齐试算答案中的默认计划编码"""

        normalized = dict(answers or {})
        plan_code = normalized.get("plan_code")
        if plan_code is None or (
            isinstance(plan_code, str) and not plan_code.strip()
        ):
            normalized["plan_code"] = DEFAULT_PLAN_CODE
        return normalized

    def _validate_answers(
        self,
        schema_json: dict[str, Any],
        answers: dict[str, Any],
    ) -> None:
        """按模板字段定义校验必填项和数值范围"""

        fields = schema_json.get("fields") or []
        missing: list[str] = []

        for field in fields:
            key = field.get("key")
            if not key:
                continue

            value = answers.get(key)
            if field.get("required") and self._is_blank(value):
                missing.append(key)
                continue
            if self._is_blank(value):
                continue
            self._validate_field_value(field, key, value)

        if missing:
            raise MissingPricingParamsError(
                f"missing required pricing params: {', '.join(missing)}"
            )

    def _validate_field_value(
        self,
        field: dict[str, Any],
        key: str,
        value: Any,
    ) -> None:
        if field.get("type") != "integer":
            return

        number = self._to_decimal(value)
        if number is None or number != number.to_integral_value():
            raise InvalidPricingParamsError(f"{key} must be an integer")

        min_value = field.get("min")
        max_value = field.get("max")
        if min_value is not None and number < Decimal(str(min_value)):
            raise InvalidPricingParamsError(
                f"{key} must be greater than or equal to {min_value}"
            )
        if max_value is not None and number > Decimal(str(max_value)):
            raise InvalidPricingParamsError(
                f"{key} must be less than or equal to {max_value}"
            )

    def _calculate_mock_premium(
        self,
        binding: ProductPricingBinding,
        answers: dict[str, Any],
    ) -> tuple[Decimal, list[PremiumBreakdownItem], list[str]]:
        """根据 mock_config 计算模拟保费和保费明细"""

        config = binding.mock_config or {}
        warnings: list[str] = []
        plan_code = str(answers.get("plan_code") or DEFAULT_PLAN_CODE)

        current = self._resolve_base_premium(config, plan_code, warnings)
        breakdown = [
            PremiumBreakdownItem(
                item="base_premium",
                name="基础保费",
                premium=self._format_money(current),
                source={"plan_code": plan_code},
            )
        ]

        age = answers.get("insured.age")
        age_factor = self._resolve_age_factor(config, age, warnings)
        current = self._apply_factor(current, age_factor)
        breakdown.append(
            PremiumBreakdownItem(
                item="age_factor",
                name="年龄系数",
                premium=self._format_money(current),
                source={"insured.age": age, "factor": float(age_factor)},
            )
        )

        coverage_factor, coverage_source = self._resolve_coverage_factor(
            config, answers
        )
        if coverage_factor is not None and coverage_source is not None:
            current = self._apply_factor(current, coverage_factor)
            breakdown.append(
                PremiumBreakdownItem(
                    item="coverage_factor",
                    name="保额系数",
                    premium=self._format_money(current),
                    source=coverage_source,
                )
            )

        for config_key, answer_key, item_code, item_name in FACTOR_SPECS:
            factor = self._resolve_map_factor(
                config=config,
                config_key=config_key,
                answer_key=answer_key,
                answers=answers,
                warnings=warnings,
            )
            if factor is None:
                continue
            current = self._apply_factor(current, factor)
            breakdown.append(
                PremiumBreakdownItem(
                    item=item_code,
                    name=item_name,
                    premium=self._format_money(current),
                    source={answer_key: answers.get(answer_key), "factor": float(factor)},
                )
            )

        return current, breakdown, warnings

    def _resolve_base_premium(
        self,
        config: dict[str, Any],
        plan_code: str,
        warnings: list[str],
    ) -> Decimal:
        base_map = config.get("base_premium_by_plan") or {}
        if plan_code in base_map:
            return Decimal(str(base_map[plan_code]))

        fallback_code = (
            DEFAULT_PLAN_CODE
            if DEFAULT_PLAN_CODE in base_map
            else next(iter(base_map), None)
        )
        if fallback_code is None:
            raise PricingCalculateError("mock_config missing base_premium_by_plan")

        warnings.append(
            f"plan_code {plan_code} is not configured in base_premium_by_plan, "
            f"fallback to {fallback_code}"
        )
        return Decimal(str(base_map[fallback_code]))

    def _resolve_age_factor(
        self,
        config: dict[str, Any],
        age: Any,
        warnings: list[str],
    ) -> Decimal:
        rules = config.get("age_factor") or []
        if age is None:
            return Decimal("1")

        age_value = self._to_decimal(age)
        if age_value is None:
            return Decimal("1")

        for rule in rules:
            min_age = rule.get("min")
            max_age = rule.get("max")
            if min_age is not None and age_value < Decimal(str(min_age)):
                continue
            if max_age is not None and age_value > Decimal(str(max_age)):
                continue
            return Decimal(str(rule.get("factor", 1)))

        warnings.append(
            f"insured.age={age} is not covered by age_factor, using factor 1.0"
        )
        return Decimal("1")

    def _resolve_coverage_factor(
        self,
        config: dict[str, Any],
        answers: dict[str, Any],
    ) -> tuple[Decimal | None, dict[str, Any] | None]:
        if not config.get("coverage_factor_enabled"):
            return None, None

        coverage_unit = config.get("coverage_unit")
        coverage_amount = answers.get("coverage.coverage_amount")
        if coverage_unit is None or coverage_amount is None:
            return None, None

        unit_value = self._to_decimal(coverage_unit)
        amount_value = self._to_decimal(coverage_amount)
        if unit_value is None or unit_value == 0 or amount_value is None:
            return None, None

        factor = amount_value / unit_value
        return factor, {
            "coverage.coverage_amount": coverage_amount,
            "coverage_unit": coverage_unit,
            "factor": float(factor),
        }

    def _resolve_map_factor(
        self,
        config: dict[str, Any],
        config_key: str,
        answer_key: str,
        answers: dict[str, Any],
        warnings: list[str],
    ) -> Decimal | None:
        factor_map = config.get(config_key)
        if not factor_map:
            return None

        raw_value = answers.get(answer_key)
        if raw_value is None:
            return None

        lookup_key = self._normalize_factor_key(raw_value)
        factor_value = factor_map.get(lookup_key)
        if factor_value is None:
            warnings.append(
                f"{answer_key}={raw_value} is not configured in {config_key}, "
                "using factor 1.0"
            )
            return Decimal("1")
        return Decimal(str(factor_value))

    def _build_external_request(
        self,
        binding: ProductPricingBinding,
        answers: dict[str, Any],
    ) -> dict[str, Any]:
        """按 field_mapping 生成发送给适配器的请求快照"""

        field_mapping = binding.field_mapping or {}
        params = {
            field_mapping[key]: value
            for key, value in answers.items()
            if key in field_mapping
        }
        return {
            "api_code": binding.api_code,
            "external_product_code": binding.external_product_code,
            "params": params,
        }

    @staticmethod
    def _is_blank(value: Any) -> bool:
        return value is None or (isinstance(value, str) and not value.strip())

    @staticmethod
    def _to_decimal(value: Any) -> Decimal | None:
        if value is None or isinstance(value, bool):
            return None
        try:
            return Decimal(str(value).strip())
        except (InvalidOperation, ValueError):
            return None

    @staticmethod
    def _normalize_factor_key(value: Any) -> str:
        if isinstance(value, bool):
            return str(value).lower()
        if isinstance(value, (int, float)):
            number = Decimal(str(value))
            if number == number.to_integral_value():
                return str(int(number))
            return str(number)
        return str(value).strip()

    @staticmethod
    def _apply_factor(value: Decimal, factor: Decimal) -> Decimal:
        return (value * factor).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

    @staticmethod
    def _format_money(value: Decimal) -> str:
        return f"{value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}"
