"""Only three NEW saved-v2 metadata/conversion/catalog cases; no mode promotion."""
from pathlib import Path
root=Path(__file__).resolve().parent
executed=root/'saved-v2-executed.py'
assert not executed.exists()
original=(root/'offline-executed.py').read_text()
changes={
    "out=root/'offline'":"out=root/'saved-v2'",
    '/tmp/apexpos-offline-admission-tests-20261222/test_offline_admission.py':
        '/tmp/apexpos-saved-v2-admission-tests-20261222/test_saved_v2_admission.py',
    'e91d19900a99b74185a18a8ff155fa6f3b79cbdb94a89c846e2ac77092ab57a4':
        'f3f9c266181335db787b80a95c349758fe9d2713888e63a7ba72cf49cc321688',
    'apex-phase11-offline-admission-source-':'apex-phase11-saved-v2-admission-source-',
    'test_offline_admission.py':'test_saved_v2_admission.py',
}
for before,after in changes.items():
    assert before in original
    original=original.replace(before,after)
executed.write_text(original)
exec(compile(original,str(executed),'exec'),{'__file__':str(executed),'__name__':'__main__'})
