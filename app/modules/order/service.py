import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.order.exceptions import (
    InvalidOrderItemsError,
    InvalidOrderQuoteError,
    OrderCancelError,
    OrderCannotCancelError,
    OrderCreateError,
    OrderIdempotencyConflictError,
    OrderNotFoundError,
    OrderQueryError,
)
from app.modules.order.models import Order
from app.modules.order.repository import OrderRepository
from app.modules.order.schemas import (
    OrderCreateRequest,
    OrderItem,
    OrderListItem,
    OrderListResponse,
)

logger = get_logger(__name__)


class OrderService:
    """订单业务逻辑层"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = OrderRepository(session)

    async def list_user_orders(self, user_id: int) -> OrderListResponse:
        """查询当前用户创建的全部投保订单"""

        try:
            orders = await self.repository.list_by_user(user_id)
        except SQLAlchemyError as exc:
            logger.exception("查询订单列表失败", user_id=user_id, error=str(exc))
            raise OrderQueryError() from exc

        logger.info(
            "订单列表查询成功",
            user_id=user_id,
            order_count=len(orders),
        )
        return OrderListResponse(
            items=[self._build_order_item(order) for order in orders]
        )

    async def create_order(
        self,
        user_id: int,
        request: OrderCreateRequest,
    ) -> OrderListItem:
        """创建投保订单，支持 idempotency_key 幂等返回已有订单"""

        try:
            if request.idempotency_key:
                existing = await self.repository.get_by_idempotency_key(
                    request.idempotency_key
                )
                if existing is not None:
                    if existing.user_id != user_id:
                        raise OrderIdempotencyConflictError()
                    result = self._build_order_item(existing)
                    await self.session.rollback()
                    logger.info(
                        "订单幂等命中，返回已有订单",
                        user_id=user_id,
                        order_id=str(result.id),
                    )
                    return result

            quote_ids = list(dict.fromkeys(request.quote_ids))
            self._validate_items(quote_ids, request.items)

            quotes = await self.repository.list_quotes_by_ids(quote_ids)
            quote_map = {quote.id: quote for quote in quotes}
            if any(quote_id not in quote_map for quote_id in quote_ids):
                raise InvalidOrderQuoteError()
            if any(
                quote_map[item.quote_id].product_id != item.product_id
                for item in request.items
            ):
                raise InvalidOrderQuoteError("报价单与产品不匹配")

            total_premium = sum(
                (quote_map[quote_id].total_premium for quote_id in quote_ids),
                Decimal("0.00"),
            )
            now = datetime.now(UTC)
            order = Order(
                id=uuid4(),
                user_id=user_id,
                thread_id=None,
                order_number=(
                    f"ORD-{now:%Y%m%d%H%M%S}-{uuid4().hex[:8].upper()}"
                ),
                confirmation_id=None,
                idempotency_key=request.idempotency_key,
                items=[
                    {
                        "quote_id": str(item.quote_id),
                        "product_id": item.product_id,
                    }
                    for item in request.items
                ],
                quote_ids=quote_ids,
                total_premium=total_premium,
                recommendation_snapshot=request.recommendation_snapshot,
                status="pending_payment",
                idempotency_fingerprint=self._build_fingerprint(request),
            )
            await self.repository.add(order)
            await self.session.commit()
        except (
            InvalidOrderItemsError,
            InvalidOrderQuoteError,
            OrderIdempotencyConflictError,
        ):
            await self.session.rollback()
            raise
        except IntegrityError as exc:
            await self.session.rollback()
            # 并发提交相同幂等键时，回查已创建的订单
            if request.idempotency_key:
                existing = await self.repository.get_by_idempotency_key(
                    request.idempotency_key
                )
                if existing is not None and existing.user_id == user_id:
                    result = self._build_order_item(existing)
                    await self.session.rollback()
                    return result
                raise OrderIdempotencyConflictError() from exc
            logger.exception(
                "创建订单失败",
                user_id=user_id,
                error=str(exc),
            )
            raise OrderCreateError() from exc
        except SQLAlchemyError as exc:
            await self.session.rollback()
            logger.exception(
                "创建订单失败",
                user_id=user_id,
                error=str(exc),
            )
            raise OrderCreateError() from exc

        logger.info(
            "订单创建成功",
            user_id=user_id,
            order_id=str(order.id),
            order_number=order.order_number,
        )
        return self._build_order_item(order)

    async def get_user_order(
        self,
        order_id: UUID,
        user_id: int,
    ) -> OrderListItem:
        """按订单 ID 查询当前用户的订单详情"""

        try:
            order = await self.repository.get_by_id(order_id, user_id)
        except SQLAlchemyError as exc:
            logger.exception(
                "查询订单详情失败",
                user_id=user_id,
                order_id=str(order_id),
                error=str(exc),
            )
            raise OrderQueryError() from exc

        if order is None:
            raise OrderNotFoundError()

        logger.info(
            "订单详情查询成功",
            user_id=user_id,
            order_id=str(order.id),
        )
        return self._build_order_item(order)

    async def cancel_order(
        self,
        order_id: UUID,
        user_id: int,
    ) -> OrderListItem:
        """取消当前用户的待支付订单，已取消订单重复取消时幂等返回"""

        try:
            order = await self.repository.get_by_id(order_id, user_id)
            if order is None:
                raise OrderNotFoundError()
            if order.status == "cancelled":
                result = self._build_order_item(order)
                await self.session.rollback()
                return result
            if order.status != "pending_payment":
                raise OrderCannotCancelError()

            order.status = "cancelled"
            await self.session.flush()
            await self.session.refresh(order)
            result = self._build_order_item(order)
            await self.session.commit()
        except (OrderNotFoundError, OrderCannotCancelError):
            await self.session.rollback()
            raise
        except SQLAlchemyError as exc:
            await self.session.rollback()
            logger.exception(
                "取消订单失败",
                user_id=user_id,
                order_id=str(order_id),
                error=str(exc),
            )
            raise OrderCancelError() from exc

        logger.info(
            "订单取消成功",
            user_id=user_id,
            order_id=str(result.id),
        )
        return result

    def _validate_items(self, quote_ids: list[UUID], items: list[OrderItem]) -> None:
        """校验订单项与报价单列表一致"""

        quote_id_set = set(quote_ids)
        item_quote_id_set = {item.quote_id for item in items}
        if item_quote_id_set != quote_id_set:
            raise InvalidOrderItemsError()

    def _build_fingerprint(self, request: OrderCreateRequest) -> str | None:
        """根据请求内容生成幂等请求指纹"""

        if not request.idempotency_key:
            return None
        payload = {
            "quote_ids": sorted(str(quote_id) for quote_id in request.quote_ids),
            "items": sorted(
                (
                    {
                        "quote_id": str(item.quote_id),
                        "product_id": item.product_id,
                    }
                    for item in request.items
                ),
                key=lambda item: (item["quote_id"], item["product_id"]),
            ),
            "recommendation_snapshot": request.recommendation_snapshot,
        }
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _build_order_item(self, order: Order) -> OrderListItem:
        """组装单个订单列表项"""

        return OrderListItem(
            id=order.id,
            user_id=order.user_id,
            thread_id=order.thread_id,
            order_number=order.order_number,
            confirmation_id=order.confirmation_id,
            idempotency_key=order.idempotency_key,
            items=[OrderItem.model_validate(item) for item in order.items],
            quote_ids=order.quote_ids,
            total_premium=order.total_premium,
            recommendation_snapshot=order.recommendation_snapshot,
            status=order.status,
            created_at=order.created_at,
            updated_at=order.updated_at,
        )
