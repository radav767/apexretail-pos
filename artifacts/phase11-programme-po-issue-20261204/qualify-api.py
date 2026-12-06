"""Dedicated UTF8 synthetic source copy; genuine lead guard, no providers."""
from pathlib import Path
import json,subprocess,shutil,tempfile,hashlib,sys
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
state=json.loads(Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-state.json').read_text());assert state['synthetic_only'] is True and state['area']=='documents' and state['port']==55449 and state['root']=='/tmp/apex-phase11-programme-tests-jvxw8_nw/documents-utf8' and state['encoding']=='UTF8' and state['database']=='apexretail_phase7c_test_phase7e'
root=Path(tempfile.mkdtemp(prefix='apex-phase11-business-doc-runtime-'));root.chmod(0o755);shutil.copytree(repo/'backend',root/'backend',ignore=shutil.ignore_patterns('__pycache__','.pytest_cache'))
guards=['backend/app/auth/current_session.py','backend/app/inventory/command_policy.py','backend/app/workflows/core.py'];hashes={}
for name in guards:
    raw=subprocess.check_output(['git','show','ec9b7e9:'+name],cwd=repo);(root/name).write_bytes(raw);hashes[name]=hashlib.sha256(raw).hexdigest()
main=root/'backend/app/main.py';value=main.read_text().replace('from app.workflows.outputs import router as document_outputs_router','from app.workflows.po_issue import router as po_issue_router\nfrom app.workflows.outputs import router as document_outputs_router').replace('app.include_router(document_outputs_router, prefix=\"/api\")','app.include_router(po_issue_router, prefix=\"/api\")\napp.include_router(document_outputs_router, prefix=\"/api\")');main.write_text(value)
env=state['env'].copy();assert env['APP_ENV']=='test' and env['BUSINESS_EMAIL_MODE']=='disabled' and env['DOCUMENT_DELIVERY_MODE']=='disabled';env['PYTHONPATH']=str(root/'backend')+':'+str(root/'backend/tests');env['APEX_PHASE7C_TEST_DATABASE_URL']=env['DATABASE_URL'];env['PYTHONDONTWRITEBYTECODE']='1'
command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-m','pytest','-p','no:cacheprovider','-q',str(root/'backend/tests/test_phase11_po_issue.py')]
selected={'--financial-only':('original_foreign_supplier_prices','financial-tests.log'),'--mixed-owner-only':('distinct_owner_enqueue','mixed-owner-tests.log'),'--discovery-only':('older_issued_copy_discovery','discovery-tests.log')}
assert not sys.argv[1:] or len(sys.argv)==2 and sys.argv[1] in selected
if sys.argv[1:]:command+=['-k',selected[sys.argv[1]][0]]
if sys.argv[1:]==['--discovery-only']:
    recovery=root/'backend/app/workflows/recovery.py';value=recovery.read_text()
    for before,after in [("from . import schema","from . import schema\nfrom .po_issue import POIssueInput,POIssueService"),("INPUTS={","INPUTS={\n 'po_issue':POIssueInput,"),("        if original.company_id!=data.company_id","        if data.original_kind=='po_issue':await POIssueService(self.db,self.actor).approval(data.company_id,original.po_id,original.approval_request_id)\n        if original.company_id!=data.company_id"),("        key=(data.request_id","        if data.original_kind=='po_issue':await POIssueService(self.db,self.actor).approval(data.company_id,original.po_id,original.approval_request_id)\n        key=(data.request_id"),("                elif committed.kind=='document_render':","                elif committed.kind=='po_issue':await POIssueService(self.db,self.actor).approval(data.company_id,original.po_id,original.approval_request_id)\n                elif committed.kind=='document_render':")]:
        assert before in value;value=value.replace(before,after,1)
    recovery.write_text(value)

r=subprocess.run(command,env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},cwd=root,capture_output=True,text=True);(out/(selected[sys.argv[1]][1] if sys.argv[1:] else 'api-tests.log')).write_text(r.stdout+r.stderr);(out/'guard-prerequisite.json').write_text(json.dumps({'commit':'ec9b7e9','source_extraction_only':True,'sha256':hashes,'runtime_copy':str(root)},indent=2)+'\n');print(r.stdout+r.stderr);raise SystemExit(r.returncode)
