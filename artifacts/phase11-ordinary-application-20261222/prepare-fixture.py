"""Copy frontend build inputs and installed dependencies into a fresh disposable directory."""
import argparse,json,shutil,tempfile
from pathlib import Path
parser=argparse.ArgumentParser()
parser.add_argument('--dependencies',type=Path,default=Path('/tmp/apex-phase11-build-xijhpj7t'))
args=parser.parse_args()
repo=Path(__file__).resolve().parents[2]
root=Path(tempfile.mkdtemp(prefix='phase11-ordinary-ui-'))
for name in ('backoffice','pos-web'):
    installed=args.dependencies/name/'node_modules'
    if installed.is_symlink() or not installed.is_dir():
        raise SystemExit(f'Use an existing non-symlinked installed dependency directory: {installed}')
    dest=root/name;dest.mkdir()
    for part in ('src','public'):
        if (repo/name/part).exists():shutil.copytree(repo/name/part,dest/part)
    for source in (repo/name).iterdir():
        if source.is_file() and source.suffix in ('.json','.ts','.html'):
            shutil.copy2(source,dest/source.name)
    shutil.copytree(installed,dest/'node_modules',symlinks=True)
shutil.copy2(Path(__file__).with_name('fixture.tsx'),root/'backoffice/fixture.tsx')
(root/'backoffice/ordinary-fixture.html').write_text('<html><body><div id="root"></div><script type="module" src="/fixture.tsx"></script></body></html>')
print(json.dumps({'isolated_frontend_workspace':str(root),'next':'Start backoffice Vite on 127.0.0.1:5197, then run browser-checks.mjs from the source repository.'},indent=2))
