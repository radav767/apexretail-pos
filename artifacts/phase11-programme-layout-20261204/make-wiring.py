"""Generate reviewable lead-owned wiring, never edit shared tracked source."""
from pathlib import Path
import difflib
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
changes={}
def change(name,old,new):
    before=changes.get(name,(repo/name).read_text());assert old in before,(name,old);changes[name]=before.replace(old,new,1)
change('backend/app/main.py','from app.workflows.outputs import router as document_outputs_router','from app.workflows.design_service import router as document_design_router\nfrom app.workflows.outputs import router as document_outputs_router')
change('backend/app/main.py','app.include_router(document_outputs_router, prefix="/api")','app.include_router(document_design_router, prefix="/api")\napp.include_router(document_outputs_router, prefix="/api")')
change('backend/app/workflows/documents.py','def render(template,snapshot):','def render(template,snapshot):\n    if template.get("layout_version")==3:\n        from .design import render_design\n        return render_design(template,snapshot)')
change('backend/app/workflows/documents.py',"payload={'renderer_version':5 if", "payload={'renderer_version':6 if template.payload.get('layout_version')==3 else 5 if")
change('backend/app/workflows/recovery.py','from . import schema','from . import schema\nfrom .design_schema import DesignInput')
change('backend/app/workflows/recovery.py','INPUTS={',"INPUTS={\n 'template_design_publish':DesignInput,")
change('backend/app/workflows/recovery.py',"{'template_publish','media_upload','media_retention'}","{'template_publish','template_design_publish','media_upload','media_retention'}")
change('backoffice/src/pages/workflowCommands.ts','|counts|templates|documents|','|counts|templates|designs|documents|')
change('backoffice/src/pages/workflowCommands.ts',"group==='templates'?'template_publish'", "group==='designs'?'template_design_publish':group==='templates'?'template_publish'")
change('backoffice/src/pages/StockWorkflowPanel.tsx','import InvoiceMatchingPanel', 'import DocumentStylePanel from "../documentDesign/DocumentStylePanel";\nimport InvoiceMatchingPanel')
marker='>Publish immutable template version</button>'
block='<DocumentStylePanel key={`document-design:${scope}`} companyId={companyId} branchId={previousTemplate?(rows("template").find(t=>t.id===previousTemplate)?.branch_id||null):branchId} previousId={previousTemplate||null} paper={paper} blocks={[...(logoId?[{kind:"logo",media_id:logoId,alignment:logoAlign,width_mm:Number(logoWidth)}]:[]),...(title.trim()?[{kind:"title",text:title}]:[]),...(documentContact.trim()?[{kind:"contact",text:documentContact}]:[]),...(sourceLayout?[{kind:"items"},{kind:"tax"},{kind:"totals"}]:[]),...(terms.trim()?[{kind:"terms",text:terms}]:[])]} disabled={disabled||!caps.templates||!title.trim()} send={send}/>'
change('backoffice/src/pages/StockWorkflowPanel.tsx',marker,marker+block)
patch=''.join(''.join(difflib.unified_diff((repo/name).read_text().splitlines(True),value.splitlines(True),fromfile='a/'+name,tofile='b/'+name,n=0)) for name,value in changes.items());(out/'shared-wiring.patch').write_text(patch)
