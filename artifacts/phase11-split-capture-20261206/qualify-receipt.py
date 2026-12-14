"""ROOT ONLY: original old-result seed, fresh isolated source, genuine AV→AW.
Existing synthetic55450 only. No provisioning/start/stop/reset/restore/stamp/role edits.
"""
import ast,base64,hashlib,json,os,re,shutil,subprocess,sys,tempfile,uuid
from pathlib import Path
assert os.geteuid()==0,'Coordinator must inspect and execute'
repo=Path(__file__).resolve().parents[2];out=Path(__file__).parent;helper=out/'qualify-api.py'
assert hashlib.sha256(helper.read_bytes()).hexdigest()=='306a7f39a408e551b43c5e3dddac535ed6c33427a7cdfaaece88169313383264'
nodes=[];removed=0
for node in ast.parse(helper.read_text()).body:
 if isinstance(node,ast.If) and isinstance(node.test,ast.Compare) and isinstance(node.test.left,ast.Name) and node.test.left.id=='action' and isinstance(node.test.comparators[0],ast.Constant) and node.test.comparators[0].value=='prepare':break
 if isinstance(node,ast.For) and isinstance(node.target,ast.Tuple) and [part.id for part in node.target.elts]==['name','digest']:
  assert ast.unparse(node.iter)=="manifest['files'].items()";removed+=1;continue
 nodes.append(node)
else:raise AssertionError('Reviewed read-only control boundary changed')
assert removed==1
ns={'__file__':str(helper),'__name__':'_receipt_bound_control'};saved_argv=sys.argv[:]
try:sys.argv=[str(helper),'inspect'];exec(compile(ast.Module(body=nodes,type_ignores=[]),str(helper),'exec'),ns)
finally:sys.argv=saved_argv
assert ns['status'].returncode==0,'Use the verified running reserved cluster only; no startup/restart'
private=ns['private'];root=ns['root'];pg=ns['pg'];base=ns['base'];cmd=ns['cmd']
accepted=json.loads((out/'SOURCE.json').read_text());accepted_sha=hashlib.sha256((out/'SOURCE.json').read_bytes()).hexdigest();privacy=json.loads((out/'PRIVACY-SOURCE.json').read_text());privacy_result=json.loads((out/'privacy-result.json').read_text())
assert privacy_result['qualified'] and privacy_result['exit_code']==0 and privacy_result['privacy_binding_sha256']==hashlib.sha256((out/'PRIVACY-SOURCE.json').read_bytes()).hexdigest()
old_control=json.loads(Path('/tmp/phase11-split-capture-state.json').read_text());old_source=Path(old_control['source'])
assert old_control['synthetic_only'] and old_control['owned_manifest_sha256']==accepted_sha and str(old_source).startswith('/tmp/apex-phase11-split-capture-source-') and old_source.resolve()==old_source
for name,digest in accepted['files'].items():
 if name.startswith('backend/'):
  expected=privacy['after_sha256'] if name==privacy['changed_file'] else digest
  assert hashlib.sha256((old_source/name).read_bytes()).hexdigest()==expected,'Qualified old backend runtime drift: '+name
for name,digest in old_control['shared'].items():assert hashlib.sha256((old_source/name).read_bytes()).hexdigest()==digest
binding_path=out/'RECEIPT-SOURCE.json';binding=json.loads(binding_path.read_text());assert binding['accepted_source_manifest_sha256']==accepted_sha and binding['contract_sha256']=='a60ce85443f4d5d41f58662bd4bbed54c9a247f9b1bd41ecc1ced27c9968f504'
assert hashlib.sha256((out/'RECEIPT-AVAILABILITY-CONTRACT.md').read_bytes()).hexdigest()==binding['contract_sha256']
assert binding['runner_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
for name,digest in binding['files'].items():assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==digest,'Receipt candidate drift: '+name
pointer=Path('/tmp/phase11-capture-receipt-state.json');action=sys.argv[1] if len(sys.argv)>1 else 'inspect';assert action in {'seed','prepare','pre-schema','inspect','migrate','tests'}
def query(sql):
 raw=cmd(base+[pg+'psql','-h',str(root),'-p','55450','-d',private['database'],'-At','-v','ON_ERROR_STOP=1','-c',"SET timezone='UTC';SET default_transaction_read_only=on;"+sql]).stdout
 return '\n'.join(line for line in raw.splitlines() if line!='SET').strip()
def preflight():
 ns['no_reserved_workers']()
 binary_version=cmd([pg+'postgres','--version']).stdout
 match=re.search(r'PostgreSQL\) ([0-9]+(?:\.[0-9]+)+)',binary_version);assert match,'Cannot verify installed PostgreSQL version'
 server_version=query("SELECT split_part(current_setting('server_version'),' ',1)")
 assert server_version==match[1],'Reserved server/binary versions differ; coordinator must qualify isolated fixture maintenance before tests/migrations. This driver never restarts a server'
 assert query("SELECT current_database()||'|'||current_user||'|'||current_setting('server_encoding')||'|'||current_setting('lc_collate')||'|'||current_setting('lc_ctype')")=='apexretail_phase7c_test_phase7e|postgres|UTF8|C|C'
 assert query("SELECT current_setting('data_directory')||'|'||current_setting('listen_addresses')||'|'||current_setting('port')||'|'||current_setting('unix_socket_directories')")==str(root/'data')+'||55450|'+str(root)
 assert query("SELECT current_setting('unix_socket_permissions')||'|'||current_setting('unix_socket_group')||'|'||current_setting('shared_buffers')||'|'||current_setting('max_connections')")=='0770|65534|32MB|24','Reserved effective runtime options differ; do not control/migrate'
 assert query("SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=current_database()")=='postgres'
 assert query("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND backend_type='client backend'")=='0','Assigned DB has active clients'
 return query('SELECT version_num FROM alembic_version')
def controls():
 tables={}
 for name in query("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename<>'alembic_version' ORDER BY tablename").splitlines():
  assert name.replace('_','').isalnum()
  tables[name]=json.loads(query('SELECT json_build_object(\'rows\',count(*),\'sha256\',encode(sha256(convert_to(COALESCE(string_agg(h,\'\' ORDER BY h),\'\'),\'UTF8\')),\'hex\')) FROM (SELECT encode(sha256(convert_to(to_jsonb(t)::text,\'UTF8\')),\'hex\') h FROM public."'+name+'" t) rows'))
 functions=json.loads(query("SELECT COALESCE(json_object_agg(p.oid::regprocedure::text,json_build_object('sha256',encode(sha256(convert_to(pg_get_functiondef(p.oid),'UTF8')),'hex'),'owner',pg_get_userbyid(p.proowner))),'{}'::json) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.prokind='f'"))
 return {'tables':tables,'functions':functions}
def test(source,names,prefix,extra=None,selection=None):
 log=out/(prefix+'.log');result_path=out/(prefix+'-result.json');assert not log.exists() and not result_path.exists(),'Preserve existing attempt before any retry'
 env={**private['env'],'PYTHONPATH':str(source/'backend')+':'+str(source/'backend/tests'),'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test'}
 for key in ['BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','SPLIT_CHECKOUT_MODE','COLLECTION_REFUND_MODE','SPLIT_COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','QUOTATION_PRICING_MODE','DISPATCH_MODE','ACCOUNTING_PREPARATION_MODE']:env[key]='disabled'
 env.update(extra or {})
 command=['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],private['python'],'-m','pytest','-p','no:cacheprovider','-q',*[str(source/'backend/tests'/name) for name in names],*(['-k',selection] if selection else [])]
 completed=subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True);log.write_text(completed.stdout+completed.stderr)
 result_path.write_text(json.dumps({'synthetic_only':True,'source':str(source),'fixture_sha256':{name:hashlib.sha256((source/'backend/tests'/name).read_bytes()).hexdigest() for name in names},'exit_code':completed.returncode,'selection':selection,'receipt_binding_sha256':hashlib.sha256(binding_path.read_bytes()).hexdigest(),'provider_invoked':False,'production_changed':False,'first_party_shell_acceptance':False},indent=2)+'\n');print(completed.stdout+completed.stderr);assert completed.returncode==0,'Target test failed; retain source/data/logs and inspect'
if action=='seed':
 assert preflight()=='p11av_split_capture' and not pointer.exists() and not (out/'receipt-seed-attempt.json').exists(),'Seed only once before AW; inspect existing state instead of repeat'
 home=Path(private['env'].get('HOME','/tmp'));assert home.is_dir() and str(home.resolve()).startswith('/tmp')
 seed=home/('.phase11-old-capture-'+uuid.uuid4().hex+'.json')
 (out/'receipt-seed-attempt.json').write_text(json.dumps({'synthetic_only':True,'private_seed_path':str(seed),'source':str(old_source),'no_automatic_repeat':True},indent=2)+'\n')
 fixture=repo/'backend/tests/test_phase11_capture_old_seed.py';target=old_source/'backend/tests'/fixture.name;assert not target.exists();shutil.copy2(fixture,target)
 test(old_source,[fixture.name],'receipt-old-seed',{'APEX_CAPTURE_OLD_SEED_PATH':str(seed)})
 assert seed.is_file() and not seed.is_symlink() and seed.stat().st_mode & 0o777==0o600
 payload=json.loads(seed.read_text());assert payload['synthetic_only'] and 'capture_receipt' not in json.loads(base64.b64decode(payload['response_b64']))
 state={'synthetic_only':True,'old_source':str(old_source),'private_seed_path':str(seed),'old_response_sha256':hashlib.sha256(base64.b64decode(payload['response_b64'])).hexdigest(),'binding_sha256':hashlib.sha256(binding_path.read_bytes()).hexdigest(),'source':None,'migration_done':False}
 pointer.write_text(json.dumps(state,indent=2)+'\n');pointer.chmod(0o600);print('One genuine old AV result/credential retained privately; no credential/customer/body printed');raise SystemExit()
assert pointer.exists(),'Create the genuine old-source seed before candidate preparation'
state=json.loads(pointer.read_text());assert state['synthetic_only'] and state['binding_sha256']==hashlib.sha256(binding_path.read_bytes()).hexdigest()
seed=Path(state['private_seed_path']);assert seed.is_file() and not seed.is_symlink() and seed.stat().st_mode & 0o777==0o600
if action=='prepare':
 assert preflight()=='p11av_split_capture' and state['source'] is None
 assert shutil.disk_usage(root).free>5*1024**3
 main=Path('/tmp/apexpos-phase11');assert not (main/'backend/.env').exists();source=Path(tempfile.mkdtemp(prefix='apex-phase11-capture-receipt-source-'));source.chmod(0o755)
 names=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z','--','backend'],cwd=main).decode().split('\0');baseline={}
 for name in sorted(set(filter(None,names))):
  original=main/name;assert not original.is_symlink() and '..' not in Path(name).parts and '.env' not in Path(name).parts
  if not original.is_file():continue
  target=source/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(original,target);baseline[name]=hashlib.sha256(target.read_bytes()).hexdigest()
 # Preserve qualified old C10 model/proof/schema/public-redaction source exactly;
 # overlay ONLY approved new receipt/availability/capture/AW source plus fixtures.
 for name in accepted['files']:
  if name.startswith('backend/'):
   target=source/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(old_source/name,target)
 for name in binding['files']:
  if name.startswith('backend/'):
   target=source/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(repo/name,target)
 patches={'backend/app/main.py':('\napp.include_router(split_checkout_router, prefix="/api")','\nfrom app.sales.split_capture import router as split_capture_router\napp.include_router(split_capture_router,prefix="/api")\napp.include_router(split_checkout_router, prefix="/api")'),'backend/app/models/__init__.py':None,'backend/app/sales/commands.py':('    subscription = await require_new_write(db, data.company_id)','    from .split_capture_proof import native_new_command_fence\n    await native_new_command_fence(db,data,actor)\n    subscription = await require_new_write(db, data.company_id)')}
 for name,patch in patches.items():
  path=source/name;text_value=path.read_text()
  if patch:assert text_value.count(patch[0])==1;text_value=text_value.replace(*patch)
  else:assert 'SplitCaptureOrigin' not in text_value;text_value+='\nfrom .split_capture import SplitCaptureOrigin\n'
  path.write_text(text_value)
 state.update(source=str(source),source_lead_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=main,text=True).strip(),baseline=baseline,sealed_backend={str(path.relative_to(source)):hashlib.sha256(path.read_bytes()).hexdigest() for path in (source/'backend').rglob('*') if path.is_file()},private_diagnostics=tempfile.mkdtemp(prefix='apex-phase11-capture-receipt-diagnostics-'))
 Path(state['private_diagnostics']).chmod(0o700);pointer.write_text(json.dumps(state,indent=2)+'\n');pointer.chmod(0o600);print('Prepared isolated current-root receipt source only; old qualified runtime and DB unchanged');raise SystemExit()
assert state['source'];source=Path(state['source']);assert str(source).startswith('/tmp/apex-phase11-capture-receipt-source-') and source.resolve()==source and not (source/'backend/.env').exists()
for name,digest in state['sealed_backend'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest,'Candidate runtime source drift: '+name
head=preflight()
if action=='inspect':print(json.dumps({'synthetic_only':True,'head':head,'source_lead_head':state['source_lead_head'],'old_response_sha256':state['old_response_sha256'],'old_runtime_preserved':True,'database_changed':False}));raise SystemExit()
if action=='pre-schema':
 assert head=='p11av_split_capture';test(source,['test_phase11_split_capture_receipt.py'],'receipt-pre-schema',{'APEX_CAPTURE_EXPECT_SCHEMA':'AV','APEX_CAPTURE_OLD_SEED_PATH':str(seed)},'actual_schema_support');raise SystemExit()
if action=='migrate':
 assert head=='p11av_split_capture' and not (out/'AW-attempt.json').exists()
 (out/'AW-attempt.json').write_text(json.dumps({'synthetic_only':True,'source_lead_head':state['source_lead_head'],'private_diagnostics':state['private_diagnostics'],'old_response_sha256':state['old_response_sha256'],'no_automatic_retry':True},indent=2)+'\n')
 before=controls();(out/'AW-before.json').write_text(json.dumps(before,indent=2)+'\n')
 env={**private['env'],'PYTHONPATH':str(source/'backend'),'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test','DATABASE_URL':f'postgresql+asyncpg://postgres@/{private["database"]}?host={root}&port=55450'}
 for key in ['BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','SPLIT_CHECKOUT_MODE','COLLECTION_REFUND_MODE','SPLIT_COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','QUOTATION_PRICING_MODE','DISPATCH_MODE','ACCOUNTING_PREPARATION_MODE']:env[key]='disabled'
 result=subprocess.run(base+['/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],private['python'],'-m','alembic','-c',str(source/'backend/alembic.ini'),'upgrade','p11aw_split_capture_receipt'],cwd=source/'backend',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True)
 log=Path(state['private_diagnostics'])/'AW-migration.log';log.write_text(result.stdout+result.stderr);log.chmod(0o600);assert result.returncode==0,'AW failed: inspect private diagnostics; never stamp/reset/replace old guards'
 assert preflight()=='p11aw_split_capture_receipt';after=controls();(out/'AW-after.json').write_text(json.dumps(after,indent=2)+'\n');assert after['tables']==before['tables'],'Existing rows changed';assert all(after['functions'].get(k)==v for k,v in before['functions'].items()),'Original guard function changed'
 state['migration_done']=True;pointer.write_text(json.dumps(state,indent=2)+'\n');pointer.chmod(0o600)
 (out/'AW-result.json').write_text(json.dumps({'synthetic_only':True,'source_lead_head':state['source_lead_head'],'genuine_start':'p11av_split_capture','genuine_end':'p11aw_split_capture_receipt','candidate_AW_sha256':binding['files']['backend/migrations/versions/p11aw_split_capture_receipt.py'],'original_tables_preserved':len(before['tables']),'original_functions_preserved':len(before['functions']),'old_response_sha256':state['old_response_sha256'],'no_old_rows_backfilled_or_functions_replaced':True,'provider_invoked':False,'production_changed':False},indent=2)+'\n');print('Genuine additive AV→AW preserved all current rows/guards including old native-style responses; no backfill');raise SystemExit()
assert action=='tests' and head=='p11aw_split_capture_receipt' and state['migration_done']
before_functions=controls()['functions'];test(source,['test_phase11_split_capture_receipt.py'],'receipt-tests',{'APEX_CAPTURE_EXPECT_SCHEMA':'AW','APEX_CAPTURE_OLD_SEED_PATH':str(seed)})
assert controls()['functions']==before_functions,'Guard changed during target tests'
