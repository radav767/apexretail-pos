"""Qualify observed review/writer interaction; old attempts remain untouched."""
import hashlib,json,shutil
from pathlib import Path
root = Path(__file__).resolve().parent
out = root/'review-boundary'
assert not out.exists()
out.mkdir()
shutil.copy2(root/'test_native_admission.py',out/'test_native_admission.py')
candidate = Path('/tmp/apexpos-review-admission-fix-20261221')
handoff = json.loads((candidate/'HANDOFF.json').read_text())
for rel,digest in handoff['files'].items():
    assert hashlib.sha256((candidate/rel).read_bytes()).hexdigest() == digest
    target = out/'prepared-review'/rel
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(candidate/rel,target)
shutil.copy2(candidate/'HANDOFF.json',out/'prepared-review/HANDOFF.json')
original = (root/'corrected-fixture/qualify.py').read_text()
needle = '# Remove ONLY an unrelated baseline Sale/SaleItem from the synthetic ancestor.'
assert original.count(needle) == 1
insert = '''
review_root = out/'prepared-review'
review_manifest = json.loads((review_root/'HANDOFF.json').read_text())['files']
for rel,digest in review_manifest.items():assert sha(review_root/rel) == digest
result = subprocess.run(['/usr/bin/patch','--batch','--fuzz=0','-p1','--directory',str(source),'--input',str(review_root/'review-only.patch')],cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True,timeout=20)
patch_results.append({'file':'prepared-review/review-only.patch','exit_code':result.returncode,'output':result.stdout+result.stderr})
assert result.returncode == 0
for rel in ['backend/app/sales/commands.py','backend/app/sales/split_capture_review.py']:
    assert sha(source/rel) == review_manifest[rel]
shutil.copy2(review_root/'tests/test_review_admission_boundary.py',source/'backend/tests/test_review_admission_boundary.py')
'''
original = original.replace(needle,insert+'\n'+needle)
needle = "controls['python'],'-m','pytest','-p','no:cacheprovider','-q',str(test)]"
assert original.count(needle) == 1
original = original.replace(needle,"controls['python'],'-m','pytest','-p','no:cacheprovider','-q',str(test),str(source/'backend/tests/test_review_admission_boundary.py')]")
executed = out/'qualify.py'
executed.write_text(original)
exec(compile(original,str(executed),'exec'),{'__file__':str(executed),'__name__':'__main__'})
