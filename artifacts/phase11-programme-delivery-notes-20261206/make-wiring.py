"""Minimal source permission + dedicated UI, no shared tracked source mutation."""
from pathlib import Path
import difflib
root=Path('/tmp/apexpos-phase11');out=Path(__file__).resolve().parent;changes={};before={}
def change(name,old,new):
 original=changes.get(name,(root/name).read_text());before.setdefault(name,(root/name).read_text());assert old in original,(name,old);changes[name]=original.replace(old,new,1)
change('backend/app/workflows/documents.py','\ndef render(template,snapshot):','\nPERMISSIONS["dispatch_transition"]="dispatch_manage"\ndef render(template,snapshot):')
change('backoffice/src/pages/StockWorkflowPanel.tsx','import InvoiceMatchingPanel','import DeliveryNotePanel from "../documentDesign/DeliveryNotePanel";\nimport InvoiceMatchingPanel')
anchor='>Render snapshot — no stock or payment</button>'
mount='<DeliveryNotePanel key={`delivery-note:${scope}`} companyId={companyId} branchId={branchId} templateId={templateId} client={client} disabled={disabled} send={send}/>'
change('backoffice/src/pages/StockWorkflowPanel.tsx',anchor,anchor+mount)
(out/'shared-wiring.patch').write_text(''.join(''.join(difflib.unified_diff(before[name].splitlines(True),value.splitlines(True),fromfile='a/'+name,tofile='b/'+name,n=0)) for name,value in changes.items()))
