"""Prepare only: reviewed shared shift/report edits, no lead/source mutation."""
import difflib,hashlib,json
from pathlib import Path
lead=Path('/tmp/apexpos-phase11');out=Path(__file__).parent;files={};before={}
def edit(path,old,new,count=1):
 value=files.get(path,(lead/path).read_text());assert value.count(old)==count,(path,old,value.count(old))
 before.setdefault(path,(lead/path).read_text());files[path]=value.replace(old,new)
edit('backend/app/shifts/service.py',
 '        from .collection_accounting import activity as collection_activity\n',
 '        from .collection_accounting import activity as collection_activity\n        from .split_collection_accounting import activity as combined_activity\n',2)
edit('backend/app/shifts/service.py',
 '        collection=await collection_activity(db,shift_id,code)\n',
 '        collection=await collection_activity(db,shift_id,code)\n        combined=await combined_activity(db,shift_id,code)\n')
edit('backend/app/shifts/service.py',
 '        collection=await collection_activity(db,shift_id)\n',
 '        collection=await collection_activity(db,shift_id)\n        combined=await combined_activity(db,shift_id)\n')
edit('backend/app/shifts/service.py',
 "+split['cash_refund_original']+collection['cash_refund_original']",
 "+split['cash_refund_original']+collection['cash_refund_original']+combined['cash_refund_original']")
edit('backend/app/shifts/service.py',
 "+split['cash_refund_base']+collection['cash_refund_base']",
 "+split['cash_refund_base']+collection['cash_refund_base']+combined['cash_refund_base']")
edit('backend/app/accounting/tender_flows.py',
 "SQL=text('''\n", "from .split_collection_flows import FLOW_UNION as SPLIT_COLLECTION_FLOW_UNION\n\nSQL=text('''\n")
edit('backend/app/accounting/tender_flows.py',
 "s.payment_method NOT IN ('split_refund','collection_refund')\n), converted AS (",
 "s.payment_method NOT IN ('split_refund','collection_refund','split_collection_refund')\n UNION ALL\n'''+SPLIT_COLLECTION_FLOW_UNION+'''\n), converted AS (")
edit('backend/app/sales/schema.py',
 '    collection_accounting: dict | None = None\n',
 '    collection_accounting: dict | None = None\n    split_collection_accounting: dict | None = Field(default=None, exclude_if=lambda value: value is None)\n')
edit('backend/app/sales/service.py',
 '        mark_reprint: bool = True,\n    ):',
 '        mark_reprint: bool = True,\n        _preparing_split_collection_refund: bool = False,\n    ):')
edit('backend/app/sales/service.py',
 "        if mark_reprint:\n            sale.reprint_count",
 "        combined_snapshot=None\n        if _preparing_split_collection_refund and (mark_reprint or sale.payment_method!='split_collection_refund' or not getattr(self.repo,'split_collection_refund_capable',False) or not getattr(self.repo,'new_command',False)):\n            raise HTTPException(409,'Internal combined receipt preparation requires the new atomic command repository')\n        if sale.payment_method=='split_collection_refund' and not _preparing_split_collection_refund:\n            from app.workflows.core import WorkflowService\n            await WorkflowService(self.repo.db,actor).current_context(company_id,sale.branch_id)\n            from .split_collection_receipts import snapshot as combined_snapshot_for\n            combined_snapshot=await combined_snapshot_for(self.repo.db,sale)\n        if mark_reprint:\n            sale.reprint_count")
edit('backend/app/sales/service.py',
 "        if collection_snapshot is not None:result['collection_accounting']=collection_snapshot\n",
 "        if collection_snapshot is not None:result['collection_accounting']=collection_snapshot\n        if combined_snapshot is not None:result['split_collection_accounting']=combined_snapshot\n")
patch=''.join(''.join(difflib.unified_diff(before[p].splitlines(True),value.splitlines(True),fromfile='a/'+p,tofile='b/'+p)) for p,value in files.items())
(out/'lead-shift-report.patch').write_text(patch)
(out/'parity-baseline.json').write_text(json.dumps({'files':{p:hashlib.sha256(v.encode()).hexdigest() for p,v in before.items()},'patch_sha256':hashlib.sha256(patch.encode()).hexdigest(),'source_changed':False,'acceptance':False},indent=2)+'\n')
print('Shared shift/report patch prepared; not applied')
