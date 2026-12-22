"""Preserve split wrapper; run only changed capture and wrapper cases."""
import hashlib,json,shutil
from pathlib import Path
root = Path(__file__).resolve().parent
out = root/'capture-final'
assert not out.exists()
out.mkdir()
shutil.copytree(root/'review-boundary/prepared-review',out/'prepared-review')
for name in ['test_native_admission.py','test_capture_admission.py']:
    shutil.copy2(root/name,out/name)
candidate = Path('/tmp/apexpos-review-admission-preserve-split-20261221')
declared = json.loads((candidate/'HANDOFF.json').read_text())['files']
for name,digest in {**declared,'HANDOFF.json':hashlib.sha256((candidate/'HANDOFF.json').read_bytes()).hexdigest()}.items():
    path = candidate/name
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    target = out/'prepared-wrapper'/name
    target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
original = (root/'review-boundary/qualify.py').read_text()
needle = '# Remove ONLY an unrelated baseline Sale/SaleItem from the synthetic ancestor.'
assert original.count(needle) == 1
insert = '''
wrapper_root=out/'prepared-wrapper'
wrapper_manifest=json.loads((wrapper_root/'HANDOFF.json').read_text())['files']
for rel,digest in wrapper_manifest.items():assert sha(wrapper_root/rel)==digest
result=subprocess.run(['/usr/bin/patch','--batch','--fuzz=0','-p1','--directory',str(source),'--input',str(wrapper_root/'preserve-split-wrapper.patch')],cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True,timeout=20)
patch_results.append({'file':'prepared-wrapper/preserve-split-wrapper.patch','exit_code':result.returncode,'output':result.stdout+result.stderr})
assert result.returncode==0
for rel in ['backend/app/sales/repository.py','backend/app/sales/split.py','backend/app/sales/split_capture_review.py']:
    assert sha(source/rel)==wrapper_manifest[rel]
shutil.copy2(wrapper_root/'tests/test_review_split_wrapper.py',source/'backend/tests/test_review_split_wrapper.py')
shutil.copy2(out/'test_capture_admission.py',source/'backend/tests/test_capture_admission.py')
'''
original = original.replace(needle,insert+'\n'+needle)
needle = "str(test),str(source/'backend/tests/test_review_admission_boundary.py')]"
assert original.count(needle) == 1
original = original.replace(needle,"str(source/'backend/tests/test_capture_admission.py'),str(source/'backend/tests/test_review_split_wrapper.py')]")
executed = out/'qualify.py';executed.write_text(original)
exec(compile(original,str(executed),'exec'),{'__file__':str(executed),'__name__':'__main__'})
