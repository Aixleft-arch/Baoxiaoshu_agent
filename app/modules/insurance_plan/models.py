from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class InsurancePlan(Base, CreateAtMixin, UpdateAtMixin):
    """用户保存的保险产品组合方案"""

    __tablename__ = "insurance_plans"
    __table_args__ = (
        CheckConstraint(
            "annual_premium_budget IS NULL OR annual_premium_budget >= 0",
            name="chk_insurance_plans_budget",
        ),
        CheckConstraint(
            "status IN ('uninsured', 'applying', 'insured')",
            name="chk_insurance_plans_status",
        ),
        Index("idx_insurance_plans_user", "user_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    plan_name: Mapped[str] = mapped_column(String(120), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    insured_profile: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    annual_premium_budget: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="uninsured",
        server_default="uninsured",
    )

    items: Mapped[list["InsurancePlanItem"]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
    )


class InsurancePlanItem(Base, CreateAtMixin, UpdateAtMixin):
    """保险组合方案中的产品项"""

    __tablename__ = "insurance_plan_items"
    __table_args__ = (
        CheckConstraint("priority >= 1", name="chk_insurance_plan_items_priority"),
        CheckConstraint(
            "annual_premium_budget IS NULL OR annual_premium_budget >= 0",
            name="chk_insurance_plan_items_budget",
        ),
        CheckConstraint(
            "status IN ('uninsured', 'insured')",
            name="chk_insurance_plan_items_status",
        ),
        UniqueConstraint(
            "plan_id",
            "product_id",
            name="uk_insurance_plan_items_plan_product",
        ),
        Index("idx_insurance_plan_items_plan", "plan_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    plan_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("insurance_plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    priority: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )
    recommendation_reason: Mapped[str | None] = mapped_column(Text)
    annual_premium_budget: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="uninsured",
        server_default="uninsured",
    )

    plan: Mapped[InsurancePlan] = relationship(back_populates="items")
