from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, UpdateAtMixin


class Claim(Base, UpdateAtMixin):
    """用户理赔记录"""

    __tablename__ = "claims"
    __table_args__ = (
        CheckConstraint(
            "claim_type IN ('medical', 'accident', 'critical_illness', 'life')",
            name="chk_claims_type",
        ),
        CheckConstraint(
            "status IN ('submitted', 'reviewing', 'approved', 'rejected', 'paid')",
            name="chk_claims_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    policy_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("policies.id"),
    )
    product_id: Mapped[int | None] = mapped_column(BigInteger)
    claim_number: Mapped[str | None] = mapped_column(String(60))
    claim_type: Mapped[str] = mapped_column(String(50), nullable=False)
    amount: Mapped[Decimal | None] = mapped_column(Numeric)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="submitted",
        server_default="submitted",
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
