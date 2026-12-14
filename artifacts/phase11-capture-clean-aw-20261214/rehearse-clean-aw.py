"""Coordinator only: original synthetic AQ dump into ONE new retained sibling DB.
No restart/reset/drop/stamp/downgrade, production settings or application workers.
"""
import ast,hashlib,json,os,pwd,re,shlex,shutil,subprocess,signal,tempfile,uuid
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from datetime import datetime,timezone
assert os.geteuid()==0,'Coordinator inspection/execution only'
out=Path(__file__).resolve().parent;repo=out.parents[1]
helper=repo/'artifacts/phase11-dispatch-note-shell-20261207/restart-synthetic-documents.py'
assert hashlib.sha256(helper.read_bytes()).hexdigest()=='7381a021f062948c663296d2bc76facfb0488a021f28405256eec591d733b3cf'
# Reuse ONLY the hash-pinned read-only controls. No top-level restart code,
# argument processing, state mutation, lock, stop or start is compiled/executed.
names={'ordinary','command','process','query','ident','inventory','snapshot'}
nodes=[node for node in ast.parse(helper.read_text()).body if isinstance(node,ast.FunctionDef) and node.name in names]
assert len(nodes)==len(names)
root=Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-utf8');data=root/'data';database='apexretail_phase7c_test_phase7e';port='55450';final='p11aw_split_capture_receipt'
pg=Path('/usr/lib/postgresql/14/bin');owner=pwd.getpwnam('postgres')
opts=[str(pg/'postgres'),'-D',str(data),'-c','listen_addresses=','-c','unix_socket_permissions=0770','-c','unix_socket_group=65534','-c','shared_buffers=32MB','-c','max_connections=24','-k',str(root),'-p',port]
controlenv={'PATH':'/usr/bin:/bin','HOME':'/tmp','LC_ALL':'C','LANG':'C','PGOPTIONS':'-c default_transaction_read_only=on'}
ns={**globals(),'ROOT':root,'DATA':data,'DATABASE':database,'PORT':port,'HEAD':final,'PSQL':pg/'psql','OPTS':opts,'ENV':controlenv}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(helper),'exec'),ns)
for path in [root,data,pg]:ns['ordinary'](path,'directory')
for path in [data/'PG_VERSION',data/'postmaster.pid',data/'postmaster.opts',pg/'postgres',pg/'psql',pg/'createdb',pg/'pg_restore']:ns['ordinary'](path)
assert (data/'PG_VERSION').read_text().strip()=='14' and shlex.split((data/'postmaster.opts').read_text())==opts
process_before=ns['process']()
for binary in ['postgres','psql','createdb','pg_restore']:assert re.search(r'\b14\.25\b',ns['command']([pg/binary,'--version']))

state_path=Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/integrations-state.json');ns['ordinary'](state_path)
state=json.loads(state_path.read_text());assert state['synthetic_only'] is True and state['area']=='integrations' and state['encoding']=='UTF8' and state['root']==str(root) and state['port']==55450 and state['database']==database
stateenv=state['env'];assert stateenv['APP_ENV']=='test' and stateenv['BUSINESS_EMAIL_MODE']=='disabled' and stateenv['DOCUMENT_DELIVERY_MODE']=='disabled'
url=urlsplit(stateenv['DATABASE_URL']);query=parse_qs(url.query);assert url.scheme=='postgresql+asyncpg' and url.hostname is None and url.path=='/'+database and query=={'host':[str(root)],'port':[port]}
sealed=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((sealed/'latest-guard.txt').read_text())/'plan.json').read_text());python=state['python']
assert python==plan['python'] and hashlib.sha256(Path(python).read_bytes()).hexdigest()==plan['python_sha256']
binding=json.loads((out/'candidate-binding.json').read_text());pointer=Path('/tmp/phase11-capture-receipt-foreign-state.json');candidate=json.loads(pointer.read_text())
assert candidate['synthetic_only'] is True and candidate['migration_done'] is True and candidate['source']==binding['source'] and candidate['sealed_backend']==binding['sealed_backend'] and candidate['foreign_binding_sha256']==binding['foreign_binding_sha256']
source=Path(candidate['source']);assert str(source).startswith('/tmp/apex-phase11-capture-receipt-foreign-source-');ns['ordinary'](source,'directory');assert not (source/'backend/.env').exists() and not Path('/tmp/.env').exists()
actual={str(p.relative_to(source)) for p in (source/'backend').rglob('*') if p.is_file()};assert actual==set(binding['sealed_backend']),'Final candidate backend file inventory differs'
for name,digest in binding['sealed_backend'].items():
 assert name.startswith('backend/') and '..' not in Path(name).parts
 path=source/name;ns['ordinary'](path);assert hashlib.sha256(path.read_bytes()).hexdigest()==digest,'Final corrected candidate source drift: '+name
assert hashlib.sha256((source/'backend/requirements-runtime.lock').read_bytes()).hexdigest()==hashlib.sha256(Path('/tmp/apexpos-phase11/backend/requirements-runtime.lock').read_bytes()).hexdigest(),'Qualified runtime dependency lock differs'
assert binding['candidate_AW_sha256']==hashlib.sha256((source/'backend/migrations/versions/p11aw_split_capture_receipt.py').read_bytes()).hexdigest()
dump=Path('/tmp/apex-phase11-programme-tests-jvxw8_nw/synthetic.dump');ns['ordinary'](dump);assert dump.stat().st_size==4673440 and hashlib.sha256(dump.read_bytes()).hexdigest()=='ff382ca5ac6ba53def869a6c4155f60a59b1d167afdf5cec4e319a72e7052830'
assert shutil.disk_usage(root).free>5*1024**3,'Insufficient free-space safety margin; no sibling provisioning'
attempt=out/'attempt.json';receipt=out/'result.json';assert not attempt.exists() and not receipt.exists(),'Retained attempt exists; inspect it, never automatically retry/restore'
private=Path(tempfile.mkdtemp(prefix='apex-phase11-clean-capture-aw-'));private.chmod(0o700)

def save(name,value):
 path=private/name;assert not path.exists();path.write_text(json.dumps(value,indent=2)+'\n');path.chmod(0o600)
def snapshot(target,head):
 previous=(ns['DATABASE'],ns['HEAD'])
 try:
  ns['DATABASE'],ns['HEAD']=target,head
  value=ns['snapshot']();assert value['identity']['version_num']==140025;return value
 finally:ns['DATABASE'],ns['HEAD']=previous
def run(args,label,env=None,cwd='/tmp',timeout=300):
 command=['/usr/sbin/runuser','-u','postgres','-g','nogroup','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in (env or {'PATH':'/usr/bin:/bin','HOME':'/tmp','LC_ALL':'C','LANG':'C'}).items()],*map(str,args)]
 process=subprocess.Popen(command,cwd=cwd,env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,start_new_session=True)
 try:output,_=process.communicate(timeout=timeout)
 except subprocess.TimeoutExpired:
  os.killpg(process.pid,signal.SIGTERM)
  try:output,_=process.communicate(timeout=5)
  except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);output,_=process.communicate()
  path=private/(label+'-timeout.log');path.write_text(output);path.chmod(0o600);raise AssertionError('Exact new sibling step timed out; retain database/private diagnostics')
 path=private/(label+'.log');assert not path.exists();path.write_text(output);path.chmod(0o600);assert process.returncode==0,'Exact new sibling step failed; retain database/private diagnostics: '+label
def target_query(target,sql):
 old=ns['DATABASE']
 try:ns['DATABASE']=target;return ns['query'](sql)
 finally:ns['DATABASE']=old
def preserve(before,after):
 original={(r['identity']['schema'],r['identity']['name']):r for r in before['tables']};current={(r['identity']['schema'],r['identity']['name']):r for r in after['tables']}
 for key,value in original.items():
  if key!=('public','alembic_version'):assert current.get(key)==value,'Original populated AQ rows changed'
 old={(r['name'],r['arguments']):r for r in before['functions']['items']};new={(r['name'],r['arguments']):r for r in after['functions']['items']}
 assert all(new.get(k)==v for k,v in old.items()),'Original function/owner changed; never rewrite old guards'
 oldowners={(r['schema'],r['name']):r for r in before['ownership']['tables']};newowners={(r['schema'],r['name']):r for r in after['ownership']['tables']}
 assert all(newowners.get(k)==v for k,v in oldowners.items()) and before['ownership']['schema_owner']==after['ownership']['schema_owner']

original=snapshot(database,final);save('existing-before.json',original)
assert original['identity']['all_database_other_clients']==0 and len(original['tables'])==114,'Original reserved AW destination differs; coordinate before provisioning'
fresh='apex_phase11_release_capture_'+uuid.uuid4().hex[:12];assert re.fullmatch('apex_phase11_release_capture_[a-f0-9]{12}',fresh) and fresh!=database
assert target_query(database,"BEGIN READ ONLY;SELECT count(*) FROM pg_database WHERE datname='"+fresh+"';COMMIT;").strip()=='0'
attempt.write_text(json.dumps({'synthetic_only':True,'started_UTC':datetime.now(timezone.utc).isoformat(),'existing_database':database,'new_retained_database':fresh,'private_diagnostics':str(private),'candidate_binding_sha256':hashlib.sha256((out/'candidate-binding.json').read_bytes()).hexdigest(),'source':str(source),'no_automatic_retry_restore_or_delete':True},indent=2)+'\n')
assert ns['process']()==process_before
run([pg/'createdb','-h',root,'-p',port,'--template=template0','--encoding=UTF8','--lc-collate=C','--lc-ctype=C','--owner=postgres',fresh],'create-new-empty')
assert target_query(fresh,"BEGIN READ ONLY;SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p','f');COMMIT;").strip()=='0'
# No --create, --clean, --no-owner, global restore, existing DB target or stdin SQL.
run([pg/'pg_restore','-h',root,'-p',port,'-d',fresh,'--single-transaction','--exit-on-error',dump],'restore-original-synthetic-AQ-once')
aq='p11aq_supplier_match_source';before=snapshot(fresh,aq);save('new-AQ-before.json',before)
assert before['identity']['database_owner']=='postgres'
assert target_query(fresh,"BEGIN READ ONLY;SELECT current_setting('server_encoding')||'|'||current_setting('lc_collate')||'|'||current_setting('lc_ctype');COMMIT;").strip()=='UTF8|C|C'
env={k:v for k,v in stateenv.items() if not(k.startswith('APEX_') and k.endswith('DATABASE_URL'))}
env.update(DATABASE_URL=f'postgresql+asyncpg://postgres@/{fresh}?host={root}&port={port}',PYTHONPATH=str(source/'backend'),PYTHONDONTWRITEBYTECODE='1',APP_ENV='test')
for key in ['BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','SPLIT_CHECKOUT_MODE','COLLECTION_REFUND_MODE','SPLIT_COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','QUOTATION_PRICING_MODE','DISPATCH_MODE','ACCOUNTING_PREPARATION_MODE']:env[key]='disabled'
for key in ['ENTITLEMENT_PRIVATE_KEY','ENTITLEMENT_PUBLIC_KEY','ENTITLEMENT_SIGNING_KEY_CREDENTIAL']:assert not env.get(key),'Inline/alternate signing material excluded';env.pop(key,None)
heads=['p11ar_accounting_outbox','p11as_document_mail','p11at_print_bridge_grants','p11au_split_credit_refunds','p11av_split_capture',final]
for target in heads:
 assert ns['process']()==process_before,'Reserved postmaster identity changed'
 run([python,'-m','alembic','-c',source/'backend/alembic.ini','upgrade',target],target,env,cwd=source/'backend')
 assert target_query(fresh,'BEGIN READ ONLY;SELECT version_num FROM public.alembic_version;COMMIT;').strip()==target
after=snapshot(fresh,final);save('new-AW-after.json',after);preserve(before,after)
existing_after=snapshot(database,final);save('existing-after.json',existing_after);assert existing_after==original,'Existing reserved database changed during rehearsal; investigate without restoring/resetting'
assert ns['process']()==process_before
result={'synthetic_only':True,'completed_UTC':datetime.now(timezone.utc).isoformat(),'same_host_only':True,'socket':str(root),'port':55450,'server_version_num':140025,'existing_database':database,'existing_114_tables_and_functions_owners_heads_rows_unchanged':True,'new_retained_database':fresh,'original_dump_sha256':hashlib.sha256(dump.read_bytes()).hexdigest(),'genuine_start':aq,'genuine_ordered_heads':heads,'candidate_AW_sha256':binding['candidate_AW_sha256'],'candidate_source':str(source),'candidate_binding_sha256':hashlib.sha256((out/'candidate-binding.json').read_bytes()).hexdigest(),'old_populated_tables_preserved':len(before['tables'])-1,'old_functions_preserved':len(before['functions']['items']),'all_old_owners_preserved':True,'new_database_retained':True,'no_restart_reset_drop_stamp_downgrade_or_guard_rewrite':True,'application_or_provider_workers_started':False,'production_changed':False,'browser_or_release_acceptance':False,'private_diagnostics':str(private)}
receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,sort_keys=True))
