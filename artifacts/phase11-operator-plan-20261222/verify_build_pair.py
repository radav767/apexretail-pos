"""Read-only verification of the existing ordinary build pair; never rebuild or activate."""
from pathlib import Path
import json,hashlib,subprocess,re
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
pos=json.loads((repo/'artifacts/phase11-ordinary-production-build-20261222/build-result.json').read_text())
bo=json.loads((repo/'artifacts/phase11-count-operator-20261222/build-result.json').read_text())
seen=set();todo=[repo/'pos-web/src/main.tsx']
while todo:
 path=todo.pop().resolve()
 if path in seen or not path.is_file():continue
 seen.add(path)
 if path.suffix not in {'.ts','.tsx','.js','.mjs'}:continue
 for match in re.finditer(r'''(?:from\s*|import\s*\(\s*|import\s*)["']([^"']+)["']''',path.read_text()):
  value=match.group(1)
  if not value.startswith('.'):continue
  target=path.parent/value;candidates=[target]+[Path(str(target)+s) for s in ['.ts','.tsx','.js','.mjs','.css']]+[target/('index'+s) for s in ['.ts','.tsx','.js']]
  todo.extend([p for p in candidates if p.is_file()][:1])
checked={};graph={}
for path in seen:
 name=str(path.relative_to(repo));digest=sha(path.read_bytes());assert pos['input_sha256'].get(name)==digest,f'POS import differs from retained POS build: {name}';graph[name]=digest
# Include build scripts/configs/locks/public assets, not unrelated Backoffice files.
for name,digest in pos['input_sha256'].items():
 if name.startswith('pos-web/') and not name.startswith('pos-web/src/'):
  assert sha((repo/name).read_bytes())==digest,name
for name,digest in bo['input_sha256'].items():assert sha((repo/name).read_bytes())==digest,f'Current frontend source differs from E66: {name}'
for app,record in [('pos-web',pos),('backoffice',bo)]:
 dist=Path(record['isolated_source'])/app/'dist'
 artifacts=pos['artifact_sha256'][app] if app=='pos-web' else bo['artifact_sha256']
 for name,digest in artifacts.items():assert sha((dist/name).read_bytes())==digest,f'Existing artifact differs: {dist/name}'
 checked[app]={'dist':str(dist),'artifact_count':len(artifacts),'artifact_sha256':artifacts,'canonical_artifact_manifest_sha256':sha(json.dumps(artifacts,sort_keys=True,separators=(',',':')).encode())}
ring=Path(pos['public_input']['isolated_path']);assert sha(ring.read_bytes())==pos['public_input']['sha256']==bo['public_input_sha256']
status=subprocess.check_output(['git','status','--short'],cwd=repo,text=True)
result={'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip(),'build_pair':checked,'pos_local_import_sha256':graph,'public_input_sha256':pos['public_input']['sha256'],'node':pos['node'],'npm':pos['npm'],'current_backoffice_source_matches_e66':True,'current_pos_local_imports_and_build_inputs_match_e64':True,'build_repeated':False,'runtime_config_verified':False,'production_deployed':False,'full_scope_release_qualified':False,'limit':'Static relative imports plus exact source/build-input/artifact comparisons; this does not prove installed/runtime/full-scope compatibility or execute financial/security/admission workflows.'}
(out/'build-pair-verification.json').write_text(json.dumps(result,indent=2)+'\n')
print('Current ordinary source matches retained POS/Backoffice build pair; all dist/public-input hashes match; no rebuild or activation')
