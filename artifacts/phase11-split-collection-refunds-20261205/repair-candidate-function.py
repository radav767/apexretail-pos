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
old_record=json.loads((out/'migrateAU-after.json').read_text());name='validate_split_collection_refund()';before=controls();assert before['functions'][name]==old_record['functions'][name],'Candidate function no longer matches the recorded applied AU'
file=repo/'backend/migrations/versions/p11au_split_credit_refunds.py';tree=ast.parse(file.read_text());ddl=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='VALIDATE' for t in n.targets));assert ddl.startswith('CREATE FUNCTION validate_split_collection_refund()') and 'allocation record;' in ddl and 'a record;' not in ddl and 'FOR allocation IN SELECT' in ddl
old_file=source/'backend/migrations/versions/p11au_split_credit_refunds.py';old_text=old_file.read_text();old_tree=ast.parse(old_text);old_ddl=next(ast.literal_eval(n.value) for n in old_tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='VALIDATE' for t in n.targets));old_start=old_ddl.index('  FOR a IN SELECT * FROM split_collection_allocations');old_end=old_ddl.index('  END LOOP;',old_start);expected=old_ddl.replace('device record; a record; src record;','device record; allocation record; src record;');new_start=expected.index('  FOR a IN SELECT * FROM split_collection_allocations');new_end=expected.index('  END LOOP;',new_start);expected=expected[:new_start]+expected[new_start:new_end].replace('FOR a IN SELECT','FOR allocation IN SELECT').replace('a.','allocation.')+expected[new_end:];assert ddl==expected,'Repair must rename only the unassigned loop record, no monetary/auth guard changes'
(out/'function-repair-before.json').write_text(json.dumps(before,indent=2)+'\n')
statement='BEGIN; '+ddl.replace('CREATE FUNCTION','CREATE OR REPLACE FUNCTION',1)+'; COMMIT;'
r=run(['/usr/sbin/runuser','-u','postgres','-g','nogroup','--',pg+'psql','-h',str(root),'-p','55448','-d',state['database'],'-At','-v','ON_ERROR_STOP=1','-c',statement]);(out/'function-repair.log').write_text(r.stdout+r.stderr);assert r.returncode==0,'Candidate-only replacement failed; no reset/stamp'
after=controls();assert before['tables']==after['tables'],'Any existing row changed';assert all(after['functions'].get(k)==v for k,v in before['functions'].items() if k!=name),'Original AH/X/Y/Z or other function changed';assert before['functions'][name]['owner']==after['functions'][name]['owner'];assert preflight()['head']=='p11au_split_credit_refunds';(out/'function-repair-after.json').write_text(json.dumps(after,indent=2)+'\n')
old_sha=control['candidate_AU'];new_sha=hashlib.sha256(file.read_bytes()).hexdigest();old_file.write_bytes(file.read_bytes());control['candidate_AU']=new_sha;control['owned']['backend/migrations/versions/p11au_split_credit_refunds.py']=new_sha;control['synthetic_function_amendment']={'actual_applied_AU_sha256':old_sha,'new_candidate_AU_sha256':new_sha,'only_function':name,'clean_AT_to_final_AU_rehearsal_required':True};Path('/tmp/phase11-split-collection-state.json').write_text(json.dumps(control));Path('/tmp/phase11-split-collection-state.json').chmod(0o600);(out/'source.json').write_text(json.dumps(control,indent=2)+'\n')
result={'function':name,'previous_definition':before['functions'][name],'new_definition':after['functions'][name],'actual_applied_AU_sha256':old_sha,'amended_candidate_AU_sha256':new_sha,'tables_preserved':len(before['tables']),'other_functions_preserved':len(before['functions'])-1,'head_unchanged':'p11au_split_credit_refunds','candidate_only':True,'clean_AT_to_final_AU_rehearsal_pending':True,'production_changed':False};(out/'function-repair-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
