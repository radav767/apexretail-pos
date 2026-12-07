"""Read sealed compiler only; isolated output, no dependency installation/build."""
import hashlib,json,os,subprocess,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];out=Path(__file__).parent
sealed=Path('/tmp/apex-phase11-programme-integrated-jrv6rd5w/source/pos-web')
assert hashlib.sha256((sealed/'package-lock.json').read_bytes()).hexdigest()==hashlib.sha256((repo/'pos-web/package-lock.json').read_bytes()).hexdigest()
compiler=sealed/'node_modules/typescript/bin/tsc';assert json.loads((sealed/'node_modules/typescript/package.json').read_text())['version']=='6.0.3'
node='/usr/local/bin/node';env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp'}
assert subprocess.check_output([node,'--version'],env=env,text=True).strip()=='v20.20.2'
destination=Path(tempfile.mkdtemp(prefix='apex-split-collection-client-'));(destination/'package.json').write_text('{"type":"module"}')
files=['pos-web/src/refunds/splitCollectionCommand.ts','pos-web/src/refunds/splitCollectionReceipt.ts']
command=[node,str(compiler),'--ignoreConfig','--target','ES2023','--module','ES2022','--moduleResolution','bundler','--lib','ES2023,DOM','--skipLibCheck','--outDir',str(destination),*[str(repo/p) for p in files]]
compiled=subprocess.run(command,cwd='/tmp',env=env,capture_output=True,text=True);log=compiled.stdout+compiled.stderr
if compiled.returncode==0:
 tested=subprocess.run([node,str(out/'receipt-command-checks.mjs'),str(destination)],cwd='/tmp',env=env,capture_output=True,text=True);log+=tested.stdout+tested.stderr;code=tested.returncode
else:code=compiled.returncode
for suffix in ['.log','-result.json']:
 path=out/('client-pure'+suffix)
 if path.exists():
  archive=out/('client-pure.prior-'+hashlib.sha256(path.read_bytes()).hexdigest()[:16]+suffix)
  if not archive.exists():archive.write_bytes(path.read_bytes())
(out/'client-pure.log').write_text(log);(out/'client-pure-result.json').write_text(json.dumps({'exit_code':code,'node':'v20.20.2','compiler':'6.0.3','source':{p:hashlib.sha256((repo/p).read_bytes()).hexdigest() for p in files},'checks_sha256':hashlib.sha256((out/'receipt-command-checks.mjs').read_bytes()).hexdigest(),'isolated_output':str(destination),'dependencies_changed':False,'synthetic_only':True,'browser_or_printer_acceptance':False},indent=2)+'\n');print(log);raise SystemExit(code)
