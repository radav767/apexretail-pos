"""Retain first fixture failure; remove its now-unneeded SaleItem reference."""
from pathlib import Path
import shutil

root = Path(__file__).resolve().parent
out = root/'corrected-fixture'
assert not out.exists()
out.mkdir()
shutil.copy2(root/'test_native_admission.py',out/'test_native_admission.py')
original = (root/'qualify.py').read_text()
needle = "test = source/'backend/tests/test_native_admission.py'"
assert original.count(needle) == 1
fix = '''
fixture_text = fixture.read_text()
assert fixture_text.count('self.db.add_all([self.item, self.session])') == 1
fixture.write_text(fixture_text.replace('self.db.add_all([self.item, self.session])','self.db.add(self.session)'))
'''
original = original.replace(needle,fix+'\n'+needle)
executed = out/'qualify.py'
executed.write_text(original)
exec(compile(original,str(executed),'exec'),{'__file__':str(executed),'__name__':'__main__'})
