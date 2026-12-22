"""Only three NEW independent cases; earlier lifecycle/boundary passes retained."""
from pathlib import Path
import shutil
root = Path(__file__).resolve().parent
out = root/'races'
assert not out.exists()
out.mkdir()
shutil.copytree(root/'review-boundary/prepared-review',out/'prepared-review')
for name in ['test_native_admission.py','test_native_admission_races.py']:
    shutil.copy2(root/name,out/name)
original = (root/'review-boundary/qualify.py').read_text()
needle = "for path in source.rglob('*.py'):ast.parse(path.read_bytes(),filename=str(path))"
assert original.count(needle) == 1
original = original.replace(needle,"shutil.copy2(out/'test_native_admission_races.py',source/'backend/tests/test_native_admission_races.py')\n"+needle)
needle = "str(test),str(source/'backend/tests/test_review_admission_boundary.py')]"
assert original.count(needle) == 1
original = original.replace(needle,"str(source/'backend/tests/test_native_admission_races.py')]")
executed = out/'qualify.py'
executed.write_text(original)
exec(compile(original,str(executed),'exec'),{'__file__':str(executed),'__name__':'__main__'})
