"""Prepare/current-root copy + BOTH builds; ROOT executes after review.
Previous closure preflight demonstrated changed shared POS inputs consumed by
Backoffice. Rebuild both; no dist reuse and no old patches reapplied.
No DB/application-server/provider operations.
"""
import hashlib,json,re,shutil,subprocess,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];lead=Path('/tmp/apexpos-phase11');out=Path(__file__).parent;old=json.loads((out/'shell-build-result.json').read_text());previous=Path(old['source'])
assert hashlib.sha256((lead/'backend/app/sales/split_collection_business_copy.py').read_bytes()).hexdigest()=='d4bdf6336bbbcf870aad74fe25b24a87955907a42e00bf32dc931de3a21984b9','Import reviewed original-parent helper first'
assert '_combined_parent=sale.payment_method=="split_collection_refund"' in (lead/'backend/app/workflows/presentation_sources.py').read_text(),'Apply reviewed new-parent-only patch first'
assert 'Review split return' in (lead/'pos-web/src/PosModulePage.tsx').read_text(),'Root observed entry fix is required'
assert subprocess.check_output(['node','--version'],text=True).strip()=='v20.20.2';assert subprocess.check_output(['npm','--version'],text=True).strip()=='10.8.2'
ring=Path('/tmp/apex-phase11-limited-final-public-ring-20261129.json');assert hashlib.sha256(ring.read_bytes()).hexdigest()=='fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf'
source=Path(tempfile.mkdtemp(prefix='apex-split-collection-integrated-shell-'))
for part in ['app','tests','migrations']:shutil.copytree(lead/'backend'/part,source/'backend'/part,ignore=shutil.ignore_patterns('__pycache__','*.pyc','.env'))
shutil.copy2(lead/'backend/alembic.ini',source/'backend/alembic.ini')
for project in ['pos-web','backoffice']:
 (source/project).mkdir()
 for directory in ['src','public','scripts','tests']:
  if (lead/project/directory).exists():shutil.copytree(lead/project/directory,source/project/directory)
 for file in (lead/project).iterdir():
  if file.is_file() and file.suffix in ['.json','.ts','.html','.js','.mjs']:shutil.copy2(file,source/project/file.name)
inputs={str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob('*') if p.is_file()}
before_bo={p:h for p,h in old['assembled_files'].items() if p.startswith('backoffice/')};now_bo={p:h for p,h in inputs.items() if p.startswith('backoffice/')};changed_bo=sorted(p for p in set(before_bo)|set(now_bo) if before_bo.get(p)!=now_bo.get(p))
# Follow literal local import closure from BO; same package locks cover packages.
visited=set();shared={};changed_shared=[];pending=[p for p in (source/'backoffice/src').rglob('*') if p.is_file() and p.suffix in ['.ts','.tsx','.js','.jsx']]
pattern=re.compile(r'''(?:from\s*|import\s*\(\s*|import\s*)['"]([^'"]+)['"]''')
while pending:
 file=pending.pop();relative=str(file.relative_to(source))
 if relative in visited:continue
 visited.add(relative)
 if relative.startswith('pos-web/'):
  digest=hashlib.sha256(file.read_bytes()).hexdigest();shared[relative]=digest
  if old['assembled_files'].get(relative)!=digest:changed_shared.append(relative)
 text=file.read_text();assert 'import.meta.glob' not in text,'Dynamic dependency closure needs explicit review'
 for match in pattern.finditer(text):
  name=match.group(1)
  if not name.startswith('.'):continue
  target=(file.parent/name).resolve();candidates=[target,*[Path(str(target)+ext) for ext in ['.ts','.tsx','.js','.jsx','.json','.css','.svg']],*[target/('index'+ext) for ext in ['.ts','.tsx','.js','.jsx']]]
  resolved=next((p for p in candidates if p.is_file()),None)
  if resolved is None:continue
  assert resolved.is_relative_to(source)
  if str(resolved.relative_to(source)).startswith('pos-web/') and resolved.suffix not in ['.ts','.tsx','.js','.jsx']:
   key=str(resolved.relative_to(source));digest=hashlib.sha256(resolved.read_bytes()).hexdigest();shared[key]=digest
   if old['assembled_files'].get(key)!=digest:changed_shared.append(key)
  elif resolved.suffix in ['.ts','.tsx','.js','.jsx']:pending.append(resolved)
for path,digest in old['artifacts'].items():assert hashlib.sha256((previous/path).read_bytes()).hexdigest()==digest,'Existing built bytes changed'
assert (out/'shell-refresh-preflight-failure.json').exists(),'Explicit observed shared-input mismatch and reviewed rebuild decision required'
for project in ['pos-web','backoffice']:
 assert (source/project/'package-lock.json').read_bytes()==(previous/project/'package-lock.json').read_bytes()
 assert (previous/project/'node_modules').is_dir() and not (previous/project/'node_modules').is_symlink()
 shutil.copytree(previous/project/'node_modules',source/project/'node_modules',symlinks=True)
 for path in (source/project/'node_modules').rglob('*'):
  if path.is_symlink():assert path.resolve().is_relative_to(source/project/'node_modules')
for name in ['shell-source.json','shell-build-result.json']:
 path=out/name;archive=out/(path.stem+'.prior-'+hashlib.sha256(path.read_bytes()).hexdigest()[:16]+'.json')
 if not archive.exists():archive.write_bytes(path.read_bytes())
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','VITE_API_BASE_URL':'/api','VITE_BACKOFFICE_URL':'https://backoffice.apexpos.cloud','ENTITLEMENT_PUBLIC_KEYRING_FILE':str(ring)}
results={}
for project in ['pos-web','backoffice']:
 log=out/(project+'-entry-fix-build.log');assert not log.exists(),'Review prior build attempt before retry'
 with log.open('x') as stream:r=subprocess.run(['npm','run','build'],cwd=source/project,env=env,stdout=stream,stderr=subprocess.STDOUT)
 results[project]=r.returncode
 if r.returncode:break
result={'source':str(source),'lead_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=lead,text=True).strip(),'assembled_files':inputs,'build_results':results,'backoffice_reused_only_identical_input_bytes':False,'backoffice_rebuild_required':True,'backoffice_rebuilt':'backoffice' in results,'backoffice_rebuild_reason':'Observed transitive shared POS input changed; explicit coordinator decision to rebuild both','changed_backoffice_inputs':changed_bo,'changed_shared_pos_dependencies':sorted(set(changed_shared)),'backoffice_shared_pos_dependencies':shared,'previous_source_retained':str(previous),'previous_build_receipt_sha256':hashlib.sha256(json.dumps(old,sort_keys=True).encode()).hexdigest(),'effective_public_ring_sha256':hashlib.sha256(ring.read_bytes()).hexdigest(),'production_origins':True,'dependency_installs':False,'owned_dependency_copy':True,'old_patches_reapplied':False,'database_changed':False,'production_deployed':False,'artifacts':{str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for project in results for p in (source/project/'dist').rglob('*') if p.is_file()}}
(out/'shell-source.json').write_text(json.dumps(result,indent=2)+'\n');(out/'shell-build-result.json').write_text(json.dumps(result,indent=2)+'\n');Path('/tmp/phase11-split-collection-shell-source.json').write_text(json.dumps(result));Path('/tmp/phase11-split-collection-shell-build.json').write_text(json.dumps(result));assert len(results)==2 and all(v==0 for v in results.values()),'Inspect owned build logs; previous source/build remain retained';print('Current integrated source frozen; BOTH owned apps rebuilt after observed transitive change; no DB or shared source changed')
