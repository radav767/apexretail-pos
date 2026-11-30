"""Byte-exact immutable result bound to the original refund command receipt."""
from sqlalchemy import Column,ForeignKey,String,Text,CheckConstraint
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base
class CollectionRefundResult(Base):
    __tablename__='collection_refund_results'
    __table_args__=(CheckConstraint("octet_length(result_json) BETWEEN 2 AND 2097152 AND result_sha256=encode(sha256(convert_to(result_json,'UTF8')),'hex')",name='ck_collection_result_digest'),)
    request_id=Column(UUID(as_uuid=True),ForeignKey('refund_command_receipts.request_id',ondelete='RESTRICT'),primary_key=True)
    company_id=Column(UUID(as_uuid=True),ForeignKey('companies.id'),nullable=False)
    sale_id=Column(UUID(as_uuid=True),ForeignKey('sales.id',ondelete='RESTRICT'),nullable=False,unique=True)
    result_json=Column(Text,nullable=False)
    result_sha256=Column(String(64),nullable=False)
