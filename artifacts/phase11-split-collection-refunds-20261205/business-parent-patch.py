"""New C11 parent-source path only; generic invoice/other legacy gates unchanged."""
import ast,difflib,hashlib,json
from pathlib import Path
root=Path('/tmp/apexpos-phase11');out=Path(__file__).parent;path='backend/app/workflows/presentation_sources.py';before=(root/path).read_text();after=before
def edit(old,new):
 global after
 assert after.count(old)==1,old;after=after.replace(old,new)
edit('async def committed_source(db,company,sale_id,*,refund):','async def committed_source(db,company,sale_id,*,refund,_combined_parent=False):')
edit('    validate_financials(sale,items,refund=refund)\n',"    discount_evidence=None\n    if _combined_parent:\n        if refund:unavailable()\n        from app.sales.split_collection_business_copy import validate_original\n        discount_evidence=await validate_original(db,sale,items,proof)\n    else:\n        validate_financials(sale,items,refund=refund)\n")
edit('    return sale,items,source\n',"    if discount_evidence is not None:source['discount_component_evidence']=discount_evidence\n    return sale,items,source\n")
edit('parent,original_items,parent_source=await committed_source(db,company,sale.original_sale_id,refund=False)','parent,original_items,parent_source=await committed_source(db,company,sale.original_sale_id,refund=False,_combined_parent=sale.payment_method=="split_collection_refund")')
needle="    payment=(source.get('split_collection_allocations') or source['collection_allocations'] or source['split_allocations'] or {}).get('rows',[])"
edit(needle,"    if refund and sale.payment_method=='split_collection_refund':\n        evidence=original.get('discount_component_evidence')\n        if not evidence:unavailable()\n        totals['Original sale discount']=evidence['discount_amount'] if evidence['discount_amount'] is not None else 'Not separately retained'\n        totals['Original sale-wide discount']=evidence['sale_discount_amount'] if evidence['sale_discount_amount'] is not None else 'Not separately retained'\n        totals['Original discount component evidence']=evidence['notice']\n"+needle)
ast.parse(after);patch=''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/'+path,tofile='b/'+path));(out/'lead-business-parent.patch').write_text(patch);(out/'business-parent-baseline.json').write_text(json.dumps({'path':path,'before_sha256':hashlib.sha256(before.encode()).hexdigest(),'after_sha256':hashlib.sha256(after.encode()).hexdigest(),'patch_sha256':hashlib.sha256(patch.encode()).hexdigest(),'scope':'Only original parent of new split_collection_refund customer credit-note; no request flag','old_generic_invoice_gate_unchanged':True,'lead_source_changed':False},indent=2)+'\n');print('New C11 parent-source patch prepared; no shared source changed')
