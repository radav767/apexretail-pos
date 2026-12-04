from pathlib import Path
import difflib
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent;changes={}
def change(name,old,new):
 before=changes.get(name,(repo/name).read_text());assert old in before,(name,old);changes[name]=before.replace(old,new,1)
change('backend/app/main.py','from app.workflows.outputs import router as document_outputs_router','from app.workflows.presentation_service import router as presentation_router\nfrom app.workflows.outputs import router as document_outputs_router')
change('backend/app/main.py','app.include_router(document_outputs_router, prefix="/api")','app.include_router(presentation_router, prefix="/api")\napp.include_router(document_outputs_router, prefix="/api")')
change('backend/app/workflows/recovery.py','from . import schema','from . import schema\nfrom .presentation_schema import PresentationInput')
change('backend/app/workflows/recovery.py','INPUTS={',"INPUTS={\n 'document_presentation':PresentationInput,")
change('backend/app/workflows/recovery.py',"        if original.company_id!=data.company_id", "        if data.original_kind=='document_presentation':\n            from .presentation_service import PresentationService\n            await PresentationService(self.db,self.actor).authority(original)\n        if original.company_id!=data.company_id")
change('backend/app/workflows/recovery.py',"        key=(data.request_id", "        if data.original_kind=='document_presentation':\n            await PresentationService(self.db,self.actor).authority(original)\n        key=(data.request_id")
change('backend/app/workflows/recovery.py',"                elif committed.kind=='document_render':", "                elif committed.kind=='document_presentation':\n                    await PresentationService(self.db,self.actor).authority(original)\n                elif committed.kind=='document_render':")
change('backoffice/src/pages/workflowCommands.ts','|counts|templates|documents|','|counts|templates|business-documents|documents|')
change('backoffice/src/pages/workflowCommands.ts',"group==='templates'?'template_publish'", "group==='business-documents'?'document_presentation':group==='templates'?'template_publish'")
change('backoffice/src/pages/StockWorkflowPanel.tsx','import InvoiceMatchingPanel','import BusinessDocumentPanel from "../documentDesign/BusinessDocumentPanel";\nimport InvoiceMatchingPanel')
change('backoffice/src/pages/StockWorkflowPanel.tsx','>Render snapshot — no stock or payment</button>','>Render snapshot — no stock or payment</button><BusinessDocumentPanel key={`business-document:${scope}`} templateId={templateId} sourceId={sourceId} sourceKind={sourceKind} disabled={disabled} send={send}/>')
(out/'shared-wiring.patch').write_text(''.join(''.join(difflib.unified_diff((repo/name).read_text().splitlines(True),value.splitlines(True),fromfile='a/'+name,tofile='b/'+name,n=0)) for name,value in changes.items()))
