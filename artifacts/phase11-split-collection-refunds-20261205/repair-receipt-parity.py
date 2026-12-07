"""ROOT ONLY: amend one unreleased AU function on retained synthetic data.
Not a migration stamp, downgrade, reset, production repair or clean rehearsal.
"""
import ast,hashlib,json,os,subprocess
from pathlib import Path
assert os.geteuid()==0,'Coordinator execution only'
repo=Path(__file__).resolve().parents[2];out=Path(__file__).parent;script=out/'qualify-db.py'
assert hashlib.sha256(script.read_bytes()).hexdigest()=='18cb416cc3b9ef960628935da1723ef25e787e0fc89aa8f9e28e358b77e7dcf9','Reviewed control helper changed'
# Load only definitions of the frozen helper; do not run its action dispatch.
parsed=ast.parse(script.read_text());prefix=[]
for node in parsed.body:
 if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='action' for t in node.targets):break
 prefix.append(node)
namespace={'__file__':str(script),'__name__':'_reviewed_synthetic_control'};exec(compile(ast.Module(body=prefix,type_ignores=[]),str(script),'exec'),namespace)
preflight=namespace['preflight'];controls=namespace['controls'];sql=namespace['sql'];run=namespace['run'];root=namespace['root'];source=namespace['source'];control=namespace['control'];state=namespace['state'];pg=namespace['pg']
assert preflight()['head']=='p11au_split_credit_refunds','Exact candidate head required'
old_record=json.loads((out/'result-binding-after.json').read_text());name='validate_split_collection_refund()';before=controls();assert before['functions'][name]==old_record['functions'][name],'Only reviewed6143 function may be amended'
file=repo/'backend/migrations/versions/p11au_split_credit_refunds.py'
old_file=source/'backend/migrations/versions/p11au_split_credit_refunds.py'
assert hashlib.sha256(old_file.read_bytes()).hexdigest()=='6143dd35171a98c1e44a448b0e9a046295d71c9fd8374d14a9de9385b55eb193'
def extract(path):
 tree=ast.parse(path.read_text());return next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='VALIDATE' for t in n.targets))
ddl=extract(file);old_ddl=extract(old_file)
assert file.read_text()==old_file.read_text().replace(old_ddl,ddl),'No change outside new validation function allowed'
start=ddl.index('  expected_rows:=');end=ddl.index('  RETURN NULL;',start)
without=ddl[:start]+ddl[end:]
without=without.replace('body jsonb; piece jsonb; expected_rows jsonb; expected_legs jsonb;','body jsonb;')
assert without==old_ddl,'Only exact new disclosure projection and its local variables may be added'
assert "split-collection-receipt-v1" in ddl[start:end] and "IS DISTINCT FROM" in ddl[start:end]
(out/'receipt-parity-before.json').write_text(json.dumps(before,indent=2)+'\n')
statement='BEGIN; '+ddl.replace('CREATE FUNCTION','CREATE OR REPLACE FUNCTION',1)+'; COMMIT;'
r=run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--',pg+'psql','-h',str(root),'-p','55448','-d',state['database'],'-At','-v','ON_ERROR_STOP=1','-c',statement]);(out/'receipt-parity-repair.log').write_text(r.stdout+r.stderr);assert r.returncode==0,'Candidate-only replacement failed; no reset/stamp'
after=controls();assert before['tables']==after['tables'],'Any existing row changed';assert all(after['functions'].get(k)==v for k,v in before['functions'].items() if k!=name),'Original AH/X/Y/Z or other function changed';assert before['functions'][name]['owner']==after['functions'][name]['owner'];assert preflight()['head']=='p11au_split_credit_refunds';(out/'receipt-parity-after.json').write_text(json.dumps(after,indent=2)+'\n')
old_sha=control['candidate_AU'];new_sha=hashlib.sha256(file.read_bytes()).hexdigest();old_file.write_bytes(file.read_bytes());control['candidate_AU']=new_sha;control['owned']['backend/migrations/versions/p11au_split_credit_refunds.py']=new_sha;control.setdefault('synthetic_function_amendments',[]).append({'previous':control.get('synthetic_function_amendment'),'from_AU_sha256':old_sha,'to_AU_sha256':new_sha,'only_function':name,'reason':'Bind approved new receipt disclosure exactly to original immutable allocations'});control['synthetic_function_amendment']={'actual_applied_AU_sha256':'8ec11b49fcdc568dd5bb8d5ba41ba9a1af62f69729a5d3ef64670eaf2c1850eb','new_candidate_AU_sha256':new_sha,'only_function':name,'clean_AT_to_final_AU_rehearsal_required':True};Path('/tmp/phase11-split-collection-state.json').write_text(json.dumps(control));Path('/tmp/phase11-split-collection-state.json').chmod(0o600);(out/'source.json').write_text(json.dumps(control,indent=2)+'\n')
result={'function':name,'previous_definition':before['functions'][name],'new_definition':after['functions'][name],'actual_applied_AU_sha256':old_sha,'amended_candidate_AU_sha256':new_sha,'tables_preserved':len(before['tables']),'other_functions_preserved':len(before['functions'])-1,'head_unchanged':'p11au_split_credit_refunds','candidate_only':True,'clean_AT_to_final_AU_rehearsal_pending':True,'production_changed':False};(out/'receipt-parity-repair-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
