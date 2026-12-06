"""Prepare reviewable shared integration; never edits the coordinator's checkout."""
from pathlib import Path
import difflib,hashlib,json
lead=Path('/tmp/apexpos-phase11');out=Path(__file__).resolve().parent;patch=[];binding={}
def change(name,transform):
    original=(lead/name).read_text();updated=transform(original);assert updated!=original
    binding[name]=hashlib.sha256(original.encode()).hexdigest()
    patch.extend(difflib.unified_diff(original.splitlines(True),updated.splitlines(True),fromfile='a/'+name,tofile='b/'+name))
change('backend/app/main.py',lambda s:s+'\nfrom app.workflows.media_monochrome import router as private_monochrome_router\napp.include_router(private_monochrome_router,prefix="/api")\n')
def recovery(s):
    assert '"media_monochrome"' not in s and s.count("'media_upload','media_retention'")==1
    return s.replace('INPUTS={','from .media_monochrome import MonochromeInput\nINPUTS={\n "media_monochrome":MonochromeInput,',1).replace("'media_upload','media_retention'","'media_upload','media_retention','media_monochrome'",1)
change('backend/app/workflows/recovery.py',recovery)
def commands(s):
    assert 'media-monochrome' not in s and s.count('|documents|media|outputs')==1 and s.count("group==='media'?'media_upload'")==1
    s=s.replace('|documents|media|outputs','|documents|media|media-monochrome|outputs',1).replace("group==='media'?'media_upload'","group==='media-monochrome'?'media_monochrome':group==='media'?'media_upload'",1)
    return s.replace("group==='retention'||record==='v2'","group==='retention'||group==='media-monochrome'||record==='v2'",1)
change('backoffice/src/pages/workflowCommands.ts',commands)
def panel(s):
    assert 'MonochromeLogoPanel' not in s and s.count('<label>Logo width in mm')==1
    s='import MonochromeLogoPanel from "../documentDesign/MonochromeLogoPanel";\n'+s
    return s.replace('<label>Logo width in mm','<MonochromeLogoPanel key={`monochrome:${scope}`} companyId={companyId} branchId={branchId} sourceId={logoId} client={client} disabled={disabled||!caps.templates} send={send}/><label>Logo width in mm',1)
change('backoffice/src/pages/StockWorkflowPanel.tsx',panel)
(out/'shared-wiring.patch').write_text(''.join(patch));(out/'shared-base-sha256.json').write_text(json.dumps(binding,indent=2)+'\n')
