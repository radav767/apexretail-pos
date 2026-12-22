"""Only four NEW real signed-queue/manager cases; qualified app bytes unchanged."""
from pathlib import Path
root=Path(__file__).resolve().parent
executed=root/'offline-executed.py'
assert not executed.exists()
original=(root/'qualify-orders.py').read_text()
original=original.replace("out=root/'orders'","out=root/'offline'")
start=original.index("candidate=Path('/tmp/apexpos-order-source-lock-fix-20261221')")
end=original.index("old=repo/'artifacts/phase11-checkout-abandonment-final-20261216/qualify.py'",start)
replacement='''
tests=Path('/tmp/apexpos-offline-admission-tests-20261222/test_offline_admission.py')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(tests)=='e91d19900a99b74185a18a8ff155fa6f3b79cbdb94a89c846e2ac77092ab57a4'
previous=json.loads((root/'orders/SOURCE.json').read_text())
sealed=Path(previous['source'])
for rel,digest in previous['files'].items():assert sha(sealed/rel)==digest
out.mkdir()
source=Path(tempfile.mkdtemp(prefix='apex-phase11-offline-admission-source-'))
shutil.copytree(sealed,source,dirs_exist_ok=True);source.chmod(0o755)
shutil.copy2(tests,source/'backend/tests/test_offline_admission.py')
shutil.copy2(tests,out/'test_offline_admission.py')
ast.parse(tests.read_bytes(),filename=str(tests))
(out/'SOURCE.json').write_text(json.dumps({'source':str(source),'files':{
    str(p.relative_to(source)):sha(p) for p in sorted(source.rglob('*')) if p.is_file()},
    'product_bytes_unchanged_from_orders':True},indent=2)+'\\n')
'''
original=original[:start]+replacement+original[end:]
needle="str(source/'backend/tests/test_order_admission.py'),str(source/'backend/tests/test_quotation_admission_source.py')]"
assert original.count(needle)==1
original=original.replace(needle,"str(source/'backend/tests/test_offline_admission.py')]")
executed.write_text(original)
exec(compile(original,str(executed),'exec'),{'__file__':str(executed),'__name__':'__main__'})
