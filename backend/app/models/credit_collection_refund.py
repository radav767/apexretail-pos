"""Immutable original-collection allocation journal; no public payout route."""
from sqlalchemy import Column, String, Integer, Numeric, ForeignKey, DateTime, UniqueConstraint, CheckConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base

class CreditCollectionRefund(Base):
    __tablename__='credit_collection_refunds'
    __table_args__=(
        UniqueConstraint('refund_sale_id','collection_id',name='uq_credit_refund_original_collection'),
        CheckConstraint("amount_base>0 AND amount_original>0 AND amount_base::text NOT IN ('NaN','Infinity','-Infinity') AND amount_original::text NOT IN ('NaN','Infinity','-Infinity') AND base_places_snapshot=2 AND payment_places_snapshot BETWEEN 0 AND 4 AND amount_original=round(amount_original,payment_places_snapshot)",name='ck_credit_refund_original_units'),
    )
    id=Column(UUID(as_uuid=True),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False)
    refund_sale_id=Column(UUID(as_uuid=True),ForeignKey('sales.id',ondelete='RESTRICT'),nullable=False)
    receivable_id=Column(UUID(as_uuid=True),ForeignKey('credit_receivables.id',ondelete='RESTRICT'),nullable=False)
    collection_id=Column(UUID(as_uuid=True),ForeignKey('credit_settlements.id',ondelete='RESTRICT'),nullable=False,index=True)
    collection_command_hash=Column(String(64),nullable=False)
    base_currency_code=Column(String(8),nullable=False)
    payment_currency_code=Column(String(8),nullable=False)
    base_places_snapshot=Column(Integer,nullable=False)
    payment_places_snapshot=Column(Integer,nullable=False)
    exchange_rate_id=Column(UUID(as_uuid=True),ForeignKey('currency_exchange_rates.id',ondelete='RESTRICT'))
    exchange_rate_snapshot=Column(Numeric(20,10),nullable=False)
    amount_base=Column(Numeric(12,2),nullable=False)
    amount_original=Column(Numeric(18,4),nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=func.now())
