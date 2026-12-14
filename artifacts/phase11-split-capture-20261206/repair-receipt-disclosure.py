"""ROOT ONLY. Correct ONLY the new AW malformed literal; retain all rows/old guards."""
import ast,hashlib,json,os,shutil,sys,tempfile
from pathlib import Path
assert os.geteuid()==0
out=Path(__file__).resolve().parent;repo=out.parents[1];helper=out/'qualify-receipt.py'
assert hashlib.sha256(helper.read_bytes()).hexdigest()=='0a4d0a065a36fedfe471518fcb3cea92107201fcfb7d74ba057c000d3030b089'
# Reuse the inspected read-only runtime boundary, stopping before source checks
# on the deliberately corrected two-file overlay. No helper action is executed.
nodes=[]
for node in ast.parse(helper.read_text()).body:
 if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='binding_path' for t in node.targets):break
 nodes.append(node)
else:raise AssertionError('Boundary changed')
for node in ast.parse(helper.read_text()).body:
 if isinstance(node,ast.FunctionDef) and node.name in {'query','preflight','controls','test'}:nodes.append(node)
ns={'__file__':str(helper),'__name__':'_repair_readonly'}
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(helper),'exec'),ns)
globals().update({k:v for k,v in ns.items() if not k.startswith('__')})
binding_path=out/'RECEIPT-CORRECTION.json';binding=json.loads(binding_path.read_text());assert binding['runner_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
assert hashlib.sha256((out/'RECEIPT-SOURCE.json').read_bytes()).hexdigest()==binding['historical_receipt_manifest_sha256']
for name,digest in binding['files'].items():assert hashlib.sha256((repo/name).read_bytes()).hexdigest()==digest
pointer=Path('/tmp/phase11-capture-receipt-state.json');state=json.loads(pointer.read_text());assert state['synthetic_only'] and state['migration_done'];source=Path(state['source']);assert source.resolve()==source and str(source).startswith('/tmp/apex-phase11-capture-receipt-source-')
new_pointer=Path('/tmp/phase11-capture-receipt-correction-state.json');action=sys.argv[1];assert action in {'repair','refresh','tests'}
assert preflight()=='p11aw_split_capture_receipt'
function='phase11_capture_split_disclosure_v1(uuid)';old_sha='46916d9592b0a95fd8911866d4c9ac094e4abfcf030767b01e114a7517d5aa4e'
if action=='repair':
 assert not (out/'AW-disclosure-repair-attempt.json').exists()
 for name,digest in state['sealed_backend'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest
 before=controls();assert before['functions'][function]=={'sha256':old_sha,'owner':'postgres'}
 (out/'AW-disclosure-repair-attempt.json').write_text(json.dumps({'synthetic_only':True,'old_function_sha256':old_sha,'only_function':function,'no_automatic_repeat':True},indent=2)+'\n')
 # The exact old catalog definition is checked again under a transaction and
 # converted to CREATE OR REPLACE with exactly one malformed JSON token fixed.
 sql="""BEGIN;SET LOCAL lock_timeout='3s';SET LOCAL statement_timeout='15s';DO $repair$
 DECLARE definition text;
 BEGIN
 SELECT pg_get_functiondef('public.phase11_capture_split_disclosure_v1(uuid)'::regprocedure) INTO definition;
 IF encode(sha256(convert_to(definition,'UTF8')),'hex')<>'46916d9592b0a95fd8911866d4c9ac094e4abfcf030767b01e114a7517d5aa4e' THEN RAISE EXCEPTION 'New AW function source changed';END IF;
 IF (length(definition)-length(replace(definition,'Recorded accounting only]]','')))/length('Recorded accounting only]]')<>1 THEN RAISE EXCEPTION 'Malformed literal occurrence changed';END IF;
 EXECUTE replace(definition,'Recorded accounting only]]','Recorded accounting only"]]');
 END;$repair$;COMMIT;"""
 cmd(base+[pg+'psql','-h',str(root),'-p','55450','-d',private['database'],'-v','ON_ERROR_STOP=1','-c',sql])
 assert preflight()=='p11aw_split_capture_receipt';after=controls();assert after['tables']==before['tables'];assert after['functions'][function]['owner']=='postgres';assert after['functions'][function]['sha256']!=old_sha
 assert {k:v for k,v in after['functions'].items() if k!=function}=={k:v for k,v in before['functions'].items() if k!=function}
 (out/'AW-disclosure-repair-result.json').write_text(json.dumps({'synthetic_only':True,'only_function':function,'before_sha256':old_sha,'after_sha256':after['functions'][function]['sha256'],'all_tables_preserved':len(before['tables']),'all_other_functions_preserved':len(before['functions'])-1,'all_owners_preserved':True,'no_stamp_or_backfill':True},indent=2)+'\n');print('Only new AW disclosure function corrected; all rows/other guards preserved');raise SystemExit()
assert (out/'AW-disclosure-repair-result.json').exists()
assert controls()['functions'][function]['sha256']==json.loads((out/'AW-disclosure-repair-result.json').read_text())['after_sha256']
if action=='refresh':
 assert not new_pointer.exists()
 for name,digest in state['sealed_backend'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest
 corrected=Path(tempfile.mkdtemp(prefix='apex-phase11-capture-receipt-correction-source-'));corrected.chmod(0o755)
 for name,digest in state['sealed_backend'].items():
  relative=Path(name);assert relative.parts[0]=='backend' and '..' not in relative.parts and '.env' not in relative.parts
  original=source/relative;assert original.is_file() and not original.is_symlink() and original.resolve()==original and original.is_relative_to(source)
  target=corrected/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(original,target)
 for name in binding['files']:
  assert name in state['sealed_backend'];assert not (repo/name).is_symlink();shutil.copy2(repo/name,corrected/name)
 for name,digest in state['sealed_backend'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest,'Historical candidate changed during copy'
 new_state={**state,'source':str(corrected),'historical_source':str(source),'historical_sealed_backend':state['sealed_backend'],'sealed_backend':{**state['sealed_backend'],**binding['files']},'correction_binding_sha256':hashlib.sha256(binding_path.read_bytes()).hexdigest()}
 new_pointer.write_text(json.dumps(new_state,indent=2)+'\n');new_pointer.chmod(0o600);print('Fresh isolated source with only new AW file/targeted fixture overlay; historical runtime/pointer preserved');raise SystemExit()
state=json.loads(new_pointer.read_text());source=Path(state['source']);assert source.resolve()==source and str(source).startswith('/tmp/apex-phase11-capture-receipt-correction-source-');assert state['correction_binding_sha256']==hashlib.sha256(binding_path.read_bytes()).hexdigest()
for name,digest in state['sealed_backend'].items():assert hashlib.sha256((source/name).read_bytes()).hexdigest()==digest
# The helper test function's globals must use the explicit corrected binding/state.
ns.update(state=state,binding_path=binding_path)
selection='native_foreign_places or post_flush_failure or rehashed_missing or sales_only_original_snapshot'
before=controls()['functions'];test(source,['test_phase11_split_capture_receipt.py'],'receipt-corrected-four',{'APEX_CAPTURE_EXPECT_SCHEMA':'AW','APEX_CAPTURE_OLD_SEED_PATH':state['private_seed_path']},selection);assert controls()['functions']==before
