from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class Order(Base, CreateAtMixin, UpdateAtMixin):
    """投保订单"""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending_payment', 'pending_policy', 'paid', 'completed', 'cancelled')",
            name="chk_orders_status",
        ),
        UniqueConstraint("order_number", name="orders_order_number_key"),
        UniqueConstraint("confirmation_id", name="orders_confirmation_id_key"),
        UniqueConstraint("idempotency_key", name="orders_idempotency_key_key"),
        Index("idx_orders_user", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    thread_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    order_number: Mapped[str] = mapped_column(String(40), nullable=False)
    confirmation_id: Mapped[str | None] = mapped_column(String(60))
    idempotency_key: Mapped[str | None] = mapped_column(String(160))
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    quote_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PG_UUID(as_uuid=True)),
        nullable=False,
        default=list,
        server_default=text("'{}'::uuid[]"),
    )
    total_premium: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    recommendation_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending_payment",
        server_default="pending_payment",
    )
    idempotency_fingerprint: Mapped[str | None] = mapped_column(String(64))
