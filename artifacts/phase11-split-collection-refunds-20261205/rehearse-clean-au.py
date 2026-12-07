"""ROOT REVIEW/EXECUTE ONLY: restore once into NEW retained synthetic DB.
Never restores over the existing 55448 database; no reset/drop/stamp/downgrade.
"""
import ast,hashlib,json,os,shutil,subprocess,uuid
from pathlib import Path
assert os.geteuid()==0,'Coordinator execution only'
repo=Path(__file__).resolve().parents[2];out=Path(__file__).parent;helper=out/'qualify-db.py'
assert hashlib.sha256(helper.read_bytes()).hexdigest()=='18cb416cc3b9ef960628935da1723ef25e787e0fc89aa8f9e28e358b77e7dcf9'
nodes=[]
for node in ast.parse(helper.read_text()).body:
 if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='action' for t in node.targets):break
 nodes.append(node)
ns={'__file__':str(helper),'__name__':'_reviewed_control'};exec(compile(ast.Module(body=nodes,type_ignores=[]),str(helper),'exec'),ns)
assert ns['preflight']()['head']=='p11au_split_credit_refunds'
before_current=ns['controls']();state=ns['state'];source=ns['source'];control=ns['control'];pg=ns['pg'];root=ns['root']
dump=Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/synthetic.dump')
assert dump.is_file() and not dump.is_symlink() and dump.stat().st_size==4673440
assert hashlib.sha256(dump.read_bytes()).hexdigest()=='ff382ca5ac6ba53def869a6c4155f60a59b1d167afdf5cec4e319a72e7052830'
assert shutil.disk_usage(root).free>5*1024**3,'Insufficient safety margin; do not provision'
candidate=repo/'backend/migrations/versions/p11au_split_credit_refunds.py'
assert hashlib.sha256(candidate.read_bytes()).hexdigest()==control['candidate_AU']
assert candidate.read_bytes()==(source/'backend/migrations/versions'/candidate.name).read_bytes()
for name,digest in control['genuine_predecessors'].items():assert hashlib.sha256((source/'backend/migrations/versions'/name).read_bytes()).hexdigest()==digest
receipt=out/'clean-AU-result.json';attempt=out/'clean-AU-attempt.json';assert not receipt.exists() and not attempt.exists(),'Existing attempt/result: inspect retained state; no automatic repeat'
database='apex_phase11_release_finance_'+uuid.uuid4().hex[:12]
private=Path('/tmp')/('apex-phase11-finance-clean-'+uuid.uuid4().hex);private.mkdir(mode=0o700)
base=['/usr/sbin/runuser','-u','postgres','-g','nogroup','--']
def execute(args,label):
 r=subprocess.run(base+args,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True)
 path=private/(label+'.log');path.write_text(r.stdout+r.stderr);path.chmod(0o600)
 assert r.returncode==0,'Clean rehearsal step failed; retained private diagnostics: '+label
 return r.stdout
def query(statement):
 return execute([pg+'psql','-h',str(root),'-p','55448','-d',database,'-At','-v','ON_ERROR_STOP=1','-c',statement],'query-'+uuid.uuid4().hex[:8]).strip()
assert not ns['sql']("SELECT datname FROM pg_database WHERE datname='"+database+"'")
attempt.write_text(json.dumps({'new_database':database,'private_diagnostics':str(private),'existing_database':state['database'],'candidate_AU_sha256':control['candidate_AU'],'no_automatic_retry':True},indent=2)+'\n')
execute([pg+'createdb','-h',str(root),'-p','55448','--template=template0','--encoding=UTF8','--locale=C','--owner=postgres',database],'create-empty')
(private/'binding.json').write_text(json.dumps({'database':database,'socket':str(root),'port':55448,'existing_database_preserved':state['database'],'providers_disabled':True}));(private/'binding.json').chmod(0o600)
execute([pg+'pg_restore','-h',str(root),'-p','55448','-d',database,'--no-owner','--exit-on-error',str(dump)],'restore-once')
assert query("SELECT current_setting('server_encoding')||'|'||current_setting('lc_collate')||'|'||current_setting('lc_ctype')")=='UTF8|C|C'
assert query('SELECT version_num FROM alembic_version')=='p11aq_supplier_match_source'
original_database=state['database']
def new_controls():
 try:
  state['database']=database
  return ns['controls']()
 finally:state['database']=original_database
old=new_controls();(out/'clean-AU-before.json').write_text(json.dumps(old,indent=2)+'\n')
env={**state['env'],'DATABASE_URL':f'postgresql+asyncpg://postgres@/{database}?host={root}&port=55448','PYTHONPATH':str(source/'backend'),'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test'}
for name in ['BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','SPLIT_CHECKOUT_MODE','COLLECTION_REFUND_MODE','SPLIT_COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','QUOTATION_PRICING_MODE','DISPATCH_MODE','ACCOUNTING_PREPARATION_MODE']:env[name]='disabled'
assert not (source/'backend/.env').exists()
heads=[]
for target in ['p11ar_accounting_outbox','p11as_document_mail','p11at_print_bridge_grants','p11au_split_credit_refunds']:
 r=subprocess.run(base+['/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],state['python'],'-m','alembic','-c',str(source/'backend/alembic.ini'),'upgrade',target],cwd=source/'backend',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True)
 log=private/(target+'.log');log.write_text(r.stdout+r.stderr);log.chmod(0o600);assert r.returncode==0,'Genuine migration failed; inspect private diagnostics'
 assert query('SELECT version_num FROM alembic_version')==target;heads.append(target)
new=new_controls();(out/'clean-AU-after.json').write_text(json.dumps(new,indent=2)+'\n')
assert all(new['tables'].get(k)==v for k,v in old['tables'].items()),'Restored original rows changed'
assert all(new['functions'].get(k)==v for k,v in old['functions'].items()),'Old AH/X/Y/Z or other function changed'
assert ns['preflight']()['head']=='p11au_split_credit_refunds' and ns['controls']()==before_current,'Existing database changed during clean rehearsal'
receipt.write_text(json.dumps({'new_retained_database':database,'same_host_only':True,'socket':str(root),'port':55448,'original_dump_sha256':hashlib.sha256(dump.read_bytes()).hexdigest(),'initial_head':'p11aq_supplier_match_source','genuine_heads':heads,'final_candidate_AU_sha256':control['candidate_AU'],'original_tables_preserved':len(old['tables']),'original_functions_preserved':len(old['functions']),'existing_database_unchanged':True,'new_database_retained':True,'private_diagnostics':str(private),'no_reset_drop_stamp_or_downgrade':True,'providers_invoked':False,'production_changed':False},indent=2)+'\n')
print('Clean genuine AQ→AR→AS→AT→final AU rehearsal passed; both synthetic databases retained')
