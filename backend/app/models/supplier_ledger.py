"""Append-only supplied-document payables/credits and noncash applications."""
from sqlalchemy import Column,String,Integer,Numeric,ForeignKey,UniqueConstraint,CheckConstraint,DateTime,func
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base
class SupplierLedgerEntry(Base):
    __tablename__='supplier_ledger_entries'
    __table_args__=(UniqueConstraint('company_id','supplier_id','kind','reference',name='uq_supplier_document_reference'),UniqueConstraint('company_id','supplier_id','kind','evidence_id',name='uq_supplier_document_evidence'),CheckConstraint("kind IN ('invoice','credit') AND amount_original>0 AND amount_base>=0 AND currency_places BETWEEN 0 AND 4 AND amount_original=round(amount_original,currency_places) AND exchange_rate>0",name='ck_supplier_ledger_units'))
    id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False)
    branch_id=Column(UUID(as_uuid=True),ForeignKey('branches.id'),nullable=False)
    supplier_id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),nullable=False)
    po_id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),nullable=False)
    kind=Column(String(10),nullable=False)
    source_return_id=Column(UUID(as_uuid=True),ForeignKey('workflow_commands.request_id'))
    reference=Column(String(120),nullable=False)
    evidence_id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),nullable=False)
    currency_code=Column(String(8),nullable=False)
    currency_places=Column(Integer,nullable=False)
    base_currency_code=Column(String(8),nullable=False)
    exchange_rate=Column(Numeric(20,10),nullable=False)
    amount_original=Column(Numeric(18,4),nullable=False)
    amount_base=Column(Numeric(12,2),nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=func.now())
class SupplierInvoiceReceipt(Base):
    __tablename__='supplier_invoice_receipts'
    invoice_id=Column(UUID(as_uuid=True),ForeignKey('supplier_ledger_entries.id'),primary_key=True)
    receipt_id=Column(UUID(as_uuid=True),ForeignKey('workflow_commands.request_id'),primary_key=True,unique=True)
class SupplierCreditApplication(Base):
    __tablename__='supplier_credit_applications'
    __table_args__=(CheckConstraint('amount_original>0 AND credit_base>=0 AND invoice_base>=0 AND variance_base=credit_base-invoice_base',name='ck_supplier_credit_application'),)
    id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False)
    branch_id=Column(UUID(as_uuid=True),ForeignKey('branches.id'),nullable=False)
    supplier_id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),nullable=False)
    credit_id=Column(UUID(as_uuid=True),ForeignKey('supplier_ledger_entries.id'),nullable=False)
    invoice_id=Column(UUID(as_uuid=True),ForeignKey('supplier_ledger_entries.id'),nullable=False)
    amount_original=Column(Numeric(18,4),nullable=False)
    credit_base=Column(Numeric(12,2),nullable=False)
    invoice_base=Column(Numeric(12,2),nullable=False)
    variance_base=Column(Numeric(12,2),nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=func.now())
