"""Generate minimal lead-owned integration against current root sources; no edits."""
from pathlib import Path
import difflib
repo=Path(__file__).resolve().parents[2];root=Path('/tmp/apexpos-phase11');out=Path(__file__).resolve().parent;changes={};before={}
def change(name,old,new):
 original=changes.get(name,(root/name).read_text());before.setdefault(name,(root/name).read_text());assert old in original,(name,old);changes[name]=original.replace(old,new,1)
change('backend/app/main.py','from app.workflows.outputs import router as document_outputs_router','from app.workflows.po_issue import router as po_issue_router\nfrom app.workflows.outputs import router as document_outputs_router')
change('backend/app/main.py','app.include_router(document_outputs_router, prefix="/api")','app.include_router(po_issue_router, prefix="/api")\napp.include_router(document_outputs_router, prefix="/api")')
change('backend/app/workflows/recovery.py','from . import schema','from . import schema\nfrom .po_issue import POIssueInput,POIssueService')
change('backend/app/workflows/recovery.py','INPUTS={',"INPUTS={\n 'po_issue':POIssueInput,")
change('backend/app/workflows/recovery.py',"        if original.company_id!=data.company_id", "        if data.original_kind=='po_issue':await POIssueService(self.db,self.actor).approval(data.company_id,original.po_id,original.approval_request_id)\n        if original.company_id!=data.company_id")
change('backend/app/workflows/recovery.py',"        key=(data.request_id", "        if data.original_kind=='po_issue':await POIssueService(self.db,self.actor).approval(data.company_id,original.po_id,original.approval_request_id)\n        key=(data.request_id")
change('backend/app/workflows/recovery.py',"                elif committed.kind=='document_render':", "                elif committed.kind=='po_issue':await POIssueService(self.db,self.actor).approval(data.company_id,original.po_id,original.approval_request_id)\n                elif committed.kind=='document_render':")
change('backoffice/src/pages/workflowCommands.ts','|counts|templates|','|counts|purchase-issues|templates|')
change('backoffice/src/pages/workflowCommands.ts',"group==='templates'?'template_publish'", "group==='purchase-issues'?'po_issue':group==='templates'?'template_publish'")
change('backoffice/src/pages/StockWorkflowPanel.tsx','import InvoiceMatchingPanel','import POIssuePanel from "../documentDesign/POIssuePanel";\nimport InvoiceMatchingPanel')
anchor='{caps.purchase_terms_available&&<PurchaseTermsEditor'
start=changes['backoffice/src/pages/StockWorkflowPanel.tsx'].index(anchor);end=changes['backoffice/src/pages/StockWorkflowPanel.tsx'].index('\n',start);line=changes['backoffice/src/pages/StockWorkflowPanel.tsx'][start:end]
mount='<POIssuePanel key={`po-issue:${scope}`} companyId={companyId} branchId={branchId} poId={selected?.kind==="po"?selected.id:selected?.kind==="document"&&selected.payload.po_issue_contract?selected.payload.source_id:null} documentId={selected?.kind==="document"&&selected.payload.po_issue_contract?selected.id:null} templates={rows("template")} client={client} disabled={disabled||!caps.manage_purchasing} send={send} onOpenOriginal={id=>{setTab("documents");void choose(id)}}/>'
change('backoffice/src/pages/StockWorkflowPanel.tsx',line,line+'\n      '+mount)
(out/'shared-wiring.patch').write_text(''.join(''.join(difflib.unified_diff(before[name].splitlines(True),value.splitlines(True),fromfile='a/'+name,tofile='b/'+name,n=0)) for name,value in changes.items()))
