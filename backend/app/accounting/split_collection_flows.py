"""Additive CTE rows for original C10/C11 tender-flow reporting; base/native distinct."""
FLOW_UNION='''
 SELECT 'split-credit-debt:'||h.request_id,'debt_reduction',s.id,s.branch_id,s.shift_id,s.created_at,s.receipt_number,h.base_currency_code,'credit',NULL,
 0,-h.debt_reduction_base,NULL,NULL,NULL,NULL
 FROM scoped_sales s JOIN split_collection_refunds h ON h.refund_sale_id=s.id AND h.company_id=s.company_id
 WHERE s.payment_method='split_collection_refund' AND h.debt_reduction_base>0
 UNION ALL
 SELECT CASE WHEN a.source_kind='tender' THEN 'split-original-tender-refund:'||a.tender_id ELSE 'split-credit-collection-refund:'||a.collection_id END||':'||a.id,
 'paid_refund',s.id,s.branch_id,s.shift_id,s.created_at,s.receipt_number,h.base_currency_code,'cash',a.payment_currency_code,
 -a.amount_base,0,-a.amount_original,-a.amount_original,0,a.exchange_rate_snapshot
 FROM scoped_sales s JOIN split_collection_refunds h ON h.refund_sale_id=s.id AND h.company_id=s.company_id
 JOIN split_collection_allocations a ON a.refund_sale_id=h.refund_sale_id AND a.company_id=h.company_id
 WHERE s.payment_method='split_collection_refund'
'''
