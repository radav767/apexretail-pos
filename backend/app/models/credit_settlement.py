import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CreditSettlement(Base):
    __tablename__ = "credit_settlements"
    __table_args__ = (
        CheckConstraint(
            '(base_places_snapshot IS NULL AND payment_places_snapshot IS NULL) OR '
            '(base_places_snapshot IS NOT NULL AND payment_places_snapshot IS NOT NULL '
            'AND base_places_snapshot=2 AND payment_places_snapshot BETWEEN 0 AND 4)',
            name='ck_credit_settlement_precision_snapshot',
        ),
        UniqueConstraint("company_id", "idempotency_key", name="uq_credit_settlements_company_idempotency"),
        CheckConstraint("amount > 0", name="ck_credit_settlements_amount_positive"),
        CheckConstraint("payment_method IN ('cash','card','mobile')", name="ck_credit_settlements_method"),
        CheckConstraint(
            "(tendered_amount_original IS NULL AND change_amount_original IS NULL) OR "
            "(tendered_amount_original IS NOT NULL AND change_amount_original IS NOT NULL "
            "AND original_amount IS NOT NULL AND tendered_amount_original >= original_amount "
            "AND tendered_amount_original - original_amount = change_amount_original)",
            name="ck_credit_settlements_tender_change_consistent",
        ),
    )

    # Nullable only for legacy evidence; never infer these from mutable settings.
    base_places_snapshot: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payment_places_snapshot: Mapped[int | None] = mapped_column(Integer, nullable=True)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    command_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    command_actor_type: Mapped[str | None] = mapped_column(String(10), nullable=True)
    command_actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    command_device_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id"), nullable=False)
    receivable_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("credit_receivables.id"), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False)
    shop_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shops.id"), nullable=False)
    branch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("branches.id"), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    cashier_employee_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="SET NULL"), nullable=True)
    device_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    shift_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("cashier_shifts.id", ondelete="RESTRICT"), nullable=True)
    base_currency_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    payment_currency_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    exchange_rate_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("currency_exchange_rates.id", ondelete="RESTRICT"), nullable=True)
    exchange_rate_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(20, 10), nullable=True)
    original_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    tendered_amount_original: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    change_amount_original: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(40), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(160), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    receipt_number: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
