"""Append-only received-capacity matching and versioned noncash applications."""
from sqlalchemy import Column,String,Integer,Numeric,ForeignKey,CheckConstraint,UniqueConstraint,DateTime,func
from sqlalchemy.dialects.postgresql import UUID,JSONB
from app.db.base import Base
class SupplierInvoiceV2(Base):
    __tablename__='supplier_invoices_v2'
    __table_args__=(UniqueConstraint('company_id','supplier_id','reference',name='uq_supplier_invoice_v2_reference'),UniqueConstraint('company_id','supplier_id','evidence_id',name='uq_supplier_invoice_v2_evidence'),CheckConstraint('amount_original>0 AND amount_base>0 AND currency_places BETWEEN 0 AND 4 AND exchange_rate>0',name='ck_supplier_invoice_v2_amount'))
    id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False)
    branch_id=Column(UUID(as_uuid=True),ForeignKey('branches.id'),nullable=False)
    supplier_id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),nullable=False)
    po_id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),nullable=False)
    evidence_id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),nullable=False)
    reference=Column(String(120),nullable=False)
    currency_code=Column(String(8),nullable=False)
    currency_places=Column(Integer,nullable=False)
    base_currency_code=Column(String(8),nullable=False)
    exchange_rate=Column(Numeric(20,10),nullable=False)
    amount_original=Column(Numeric(18,4),nullable=False)
    amount_base=Column(Numeric(12,2),nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=func.now())
class SupplierInvoiceMatch(Base):
    __tablename__='supplier_invoice_matches'
    __table_args__=(CheckConstraint('quantity>0',name='ck_supplier_invoice_match_quantity'),)
    invoice_id=Column(UUID(as_uuid=True),ForeignKey('supplier_invoices_v2.id'),primary_key=True)
    receipt_id=Column(UUID(as_uuid=True),ForeignKey('workflow_commands.request_id'),primary_key=True)
    line_id=Column(UUID(as_uuid=True),primary_key=True)
    quantity=Column(Numeric(12,3),nullable=False)
    payload=Column(JSONB,nullable=False)
class SupplierApplicationV2(Base):
    __tablename__='supplier_applications_v2'
    __table_args__=(CheckConstraint('(legacy_invoice_id IS NULL)<>(invoice_v2_id IS NULL) AND amount_original>0 AND credit_base>=0 AND invoice_base>=0 AND variance_base=credit_base-invoice_base',name='ck_supplier_application_v2_amount'),)
    id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False)
    branch_id=Column(UUID(as_uuid=True),ForeignKey('branches.id'),nullable=False)
    supplier_id=Column(UUID(as_uuid=True),ForeignKey('workflow_records.id'),nullable=False)
    credit_id=Column(UUID(as_uuid=True),ForeignKey('supplier_ledger_entries.id'),nullable=False)
    legacy_invoice_id=Column(UUID(as_uuid=True),ForeignKey('supplier_ledger_entries.id'))
    invoice_v2_id=Column(UUID(as_uuid=True),ForeignKey('supplier_invoices_v2.id'))
    amount_original=Column(Numeric(18,4),nullable=False)
    credit_base=Column(Numeric(12,2),nullable=False)
    invoice_base=Column(Numeric(12,2),nullable=False)
    variance_base=Column(Numeric(12,2),nullable=False)
    created_at=Column(DateTime(timezone=True),nullable=False,server_default=func.now())
