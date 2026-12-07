"""Old v2 source adoption truthfulness guard only; no legacy response/DTO change."""
import difflib,hashlib,json
from pathlib import Path
root=Path('/tmp/apexpos-phase11');out=Path(__file__).parent;p='backend/app/sales/split_history.py';before=(root/p).read_text();after=before.replace("selected['payment_method'] not in {'split','split_refund'}","selected['payment_method'] not in {'split','split_refund','split_collection_refund'}")
old="    branch=actor.employee.branch_id if actor.employee and actor.role not in {'owner','administrator'} else None\n"
assert after.count(old)==1
after=after.replace(old,"    from .split_collection_refunds import adopted\n    if await adopted(db,company,original):raise HTTPException(409,'Original source adopted combined split-credit accounting; use /sales/v4/split-credit-refunds/history for complete original-source budgets')\n"+old)
patch=''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/'+p,tofile='b/'+p));(out/'lead-history.patch').write_text(patch);(out/'history-baseline.json').write_text(json.dumps({'file':p,'source_sha256':hashlib.sha256(before.encode()).hexdigest(),'patch_sha256':hashlib.sha256(patch.encode()).hexdigest(),'lead_changed':False,'authorization_precedes_redirect':True},indent=2)+'\n');print('Old v2 bounded adoption guard prepared only')
