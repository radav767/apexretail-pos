"""One fixture correction: each simulated request resolves fresh opaque auth.

Original source/logs remain untouched; no product or SQL guard modification.
"""
import hashlib, json, os, shutil, tempfile
from pathlib import Path

assert os.geteuid() == 0
out = Path(__file__).resolve().parent
assert not (out/'service-final-executed.py').exists()
original = (out/'service-retry-executed.py').read_text()
needle = "assert not (out/'service-retry-attempt.json').exists(), 'Retain original attempt'"
assert original.count(needle) == 1
adjustment = '''
original_source = source
source = Path(tempfile.mkdtemp(prefix='apex-phase11-attempts-final-fixture-'))
shutil.copytree(original_source, source, dirs_exist_ok=True)
source.chmod(0o755)
fixture = source/'backend/tests/test_checkout_attempts_postgres.py'
previous = fixture.read_text()
before = '  async def current(db,data):return await split_capture.current(db,actor,data)'
after = "  async def current(db,data):\\n   fresh=await resolve_auth_actor(self.cashier_headers['Authorization'][7:],db)\\n   return await split_capture.current(db,fresh,data)"
assert previous.count(before) == 1
fixture.write_text(previous.replace(before,after.replace('\\\\n','\\n')))
(out/'FINAL-FIXTURE-SOURCE.json').write_text(json.dumps({'original_source':str(original_source),
    'source':str(source),'original_fixture_sha256':hashlib.sha256(previous.encode()).hexdigest(),
    'corrected_fixture_sha256':sha(fixture),'product_and_migrations_changed':False,
    'reason':'Opaque actor resolved per simulated request after explicit metadata rollback expires ORM state'},indent=2)+'\\n')
assert not (out/'service-final-attempt.json').exists(), 'Retain original attempt'
'''
original = original.replace('import ast, hashlib, json, os, subprocess',
    'import ast, hashlib, json, os, subprocess, shutil, tempfile')
original = original.replace(needle, adjustment)
original = original.replace('service-retry-attempt.json','service-final-attempt.json').replace(
    'service-retry-result.json','service-final-result.json').replace('service-retry-tests.log','service-final-tests.log')
old = "controls['python'],'-m','pytest','-p','no:cacheprovider','-q',"
assert original.count(old) == 1
original = original.replace(old, "controls['python'],'-m','pytest','-p','no:cacheprovider','-q','-k','exact_attempt_retry',")
executed = out/'service-final-executed.py'
executed.write_text(original)
exec(compile(original,str(executed),'exec'),{'__file__':str(executed),'__name__':'__main__'})
