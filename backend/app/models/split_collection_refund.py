"""New C10/C11 proof; original AH/X journals and functions remain unchanged."""
from sqlalchemy import Column,String,Integer,Numeric,Text,DateTime,ForeignKey,CheckConstraint,UniqueConstraint,func
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base

class SplitCollectionRefund(Base):
    __tablename__='split_collection_refunds'
    __table_args__=(
        UniqueConstraint('refund_sale_id',name='uq_split_collection_refund_sale'),
        CheckConstraint("source_command_hash ~ '^[a-f0-9]{64}$' AND request_hash ~ '^[a-f0-9]{64}$' AND result_sha256 ~ '^[a-f0-9]{64}$' AND octet_length(result_json) BETWEEN 1 AND 2097152 AND employee_session_version>=0",name='ck_split_collection_proof_bounds'),
        CheckConstraint("total_base>0 AND debt_reduction_base>=0 AND cash_tender_base>=0 AND cash_collection_base>=0 AND total_base=debt_reduction_base+cash_tender_base+cash_collection_base AND base_places_snapshot=2",name='ck_split_collection_base_components'),
        CheckConstraint("total_base::text NOT IN ('NaN','Infinity','-Infinity') AND debt_reduction_base::text NOT IN ('NaN','Infinity','-Infinity') AND cash_tender_base::text NOT IN ('NaN','Infinity','-Infinity') AND cash_collection_base::text NOT IN ('NaN','Infinity','-Infinity')",name='ck_split_collection_finite'),
    )
    request_id=Column(UUID(as_uuid=True),ForeignKey('refund_command_receipts.request_id',deferrable=True,initially='DEFERRED'),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False,index=True)
    branch_id=Column(UUID(as_uuid=True),ForeignKey('branches.id'),nullable=False)
    original_sale_id=Column(UUID(as_uuid=True),ForeignKey('sales.id'),nullable=False,index=True)
    refund_sale_id=Column(UUID(as_uuid=True),ForeignKey('sales.id'),nullable=False)
    receivable_id=Column(UUID(as_uuid=True),ForeignKey('credit_receivables.id'),nullable=False,index=True)
    credit_tender_id=Column(UUID(as_uuid=True),ForeignKey('sale_tenders.id'),nullable=False)
    pos_session_id=Column(UUID(as_uuid=True),ForeignKey('pos_sessions.id'),nullable=False)
    employee_session_version=Column(Integer,nullable=False)
    source_command_hash=Column(String(64),nullable=False)
    request_hash=Column(String(64),nullable=False)
    base_currency_code=Column(String(8),nullable=False)
    base_places_snapshot=Column(Integer,nullable=False)
    total_base=Column(Numeric(12,2),nullable=False)
    debt_reduction_base=Column(Numeric(12,2),nullable=False)
    cash_tender_base=Column(Numeric(12,2),nullable=False)
    cash_collection_base=Column(Numeric(12,2),nullable=False)
    result_json=Column(Text,nullable=False)
    result_sha256=Column(String(64),nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=func.now())

class SplitCollectionAllocation(Base):
    __tablename__='split_collection_allocations'
    __table_args__=(
        UniqueConstraint('refund_sale_id','tender_id',name='uq_split_collection_original_tender'),
        UniqueConstraint('refund_sale_id','collection_id',name='uq_split_collection_original_collection'),
        CheckConstraint("(source_kind='tender' AND tender_id IS NOT NULL AND collection_id IS NULL) OR (source_kind='collection' AND collection_id IS NOT NULL AND tender_id IS NULL)",name='ck_split_collection_exclusive_source'),
        CheckConstraint("amount_base>0 AND amount_original>0 AND payment_places_snapshot BETWEEN 0 AND 4 AND exchange_rate_snapshot>0 AND amount_original=round(amount_original,payment_places_snapshot) AND amount_base::text NOT IN ('NaN','Infinity','-Infinity') AND amount_original::text NOT IN ('NaN','Infinity','-Infinity') AND exchange_rate_snapshot::text NOT IN ('NaN','Infinity','-Infinity')",name='ck_split_collection_positive_native'),
    )
    id=Column(UUID(as_uuid=True),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False,index=True)
    refund_sale_id=Column(UUID(as_uuid=True),ForeignKey('split_collection_refunds.refund_sale_id',deferrable=True,initially='DEFERRED'),nullable=False,index=True)
    source_kind=Column(String(12),nullable=False)
    tender_id=Column(UUID(as_uuid=True),ForeignKey('sale_tenders.id'),index=True)
    collection_id=Column(UUID(as_uuid=True),ForeignKey('credit_settlements.id'),index=True)
    receivable_id=Column(UUID(as_uuid=True),ForeignKey('credit_receivables.id'),nullable=False)
    source_command_hash=Column(String(64),nullable=False)
    payment_currency_code=Column(String(8),nullable=False)
    payment_places_snapshot=Column(Integer,nullable=False)
    exchange_rate_id=Column(UUID(as_uuid=True),ForeignKey('currency_exchange_rates.id'))
    exchange_rate_snapshot=Column(Numeric(20,10),nullable=False)
    amount_base=Column(Numeric(12,2),nullable=False)
    amount_original=Column(Numeric(18,4),nullable=False)
    allocation_variance_base=Column(Numeric(12,2),nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=func.now())
