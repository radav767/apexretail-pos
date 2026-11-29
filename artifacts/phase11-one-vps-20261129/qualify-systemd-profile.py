"""Stage one owned test runtime and one-shot transient unit, never touch live unit."""
import contextlib,hashlib,io,json,os,runpy,shutil,subprocess,sys,tempfile
from pathlib import Path
assert os.geteuid()==0
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
os.umask(0o077)
root=Path(tempfile.mkdtemp(prefix='apex-phase11-qualification-',dir='/opt'));root.chmod(0o755)
sealed=Path('/tmp/apex-phase11-independent-release-5lrb0b7l');plan=json.loads((Path((sealed/'latest-guard.txt').read_text())/'plan.json').read_text())
oldroot=Path(plan['payload']);assert hashlib.sha256(Path(plan['python']).read_bytes()).hexdigest()==plan['python_sha256']
for name in ['runtime','venv']:shutil.copytree(oldroot/name,root/name,symlinks=False)
cfg=root/'venv/pyvenv.cfg';cfg.write_text(cfg.read_text().replace(str(oldroot),str(root)))
candidate=Path('/tmp/apex-phase11-finite-candidate-257lzilw/source/backend')
shutil.copytree(candidate,root/'backend',ignore=shutil.ignore_patterns('__pycache__','.env'))
worker=root/'service-profile-worker.py';shutil.copyfile(out/worker.name,worker)
for p in root.rglob('*'):
    if p.is_dir():p.chmod(0o755)
    elif p.is_file():p.chmod(0o755 if p.parent.name=='bin' else 0o644)
old=sys.argv;sys.argv=['production_preflight.py']
try:
    with contextlib.redirect_stdout(io.StringIO()):live=runpy.run_path(str(repo/'artifacts/phase11-limited-release-20261127/production_preflight.py'))
finally:sys.argv=old
assert live['report']['effective_signer_matches_active_ring_key']
settings=live['candidate'];values=live['environment']
public=root/'production-public-ring.json';public.write_bytes(Path(settings.entitlement_public_keyring_file).read_bytes());public.chmod(0o444)
assert hashlib.sha256(public.read_bytes()).hexdigest()==live['report']['entitlement_public_ring_sha256']
credential=None
for p in live['files']:
    for line in p.read_text().splitlines():
        if line.strip().startswith('LoadCredential='):
            value=line.strip().split('=',1)[1]
            if value.startswith(settings.entitlement_signing_key_credential+':'):credential=value
assert credential and '%' not in credential
env={k.upper():values[k.upper()] for k in settings.model_fields if k.upper() in values and k not in ['entitlement_private_key','entitlement_public_key','entitlement_signing_key_file']}
for key in ['SPLIT_CHECKOUT_MODE','QUOTATION_PRICING_MODE','BUSINESS_EMAIL_MODE','DOCUMENT_DELIVERY_MODE']:env[key]='disabled'
env.update({'APP_ENV':'production','ENTITLEMENT_SIGNING_KEY_CREDENTIAL':settings.entitlement_signing_key_credential,'ENTITLEMENT_PUBLIC_KEYRING_FILE':str(public),'PYTHONPATH':str(root/'backend'),'PYTHONDONTWRITEBYTECODE':'1'})
state=json.loads(Path('/tmp/phase11-one-vps-backup-state.json').read_text())
envfile=root/'qualification.env';env.update({'QUALIFICATION_ENV_FILE':str(envfile),'QUALIFICATION_BACKUP_SENTINEL':state['protected_backup_path']+'/capture.json'})
assert all('\n' not in value and '\r' not in value for value in env.values())
envfile.write_text(''.join(k+'='+json.dumps(v)+'\n' for k,v in sorted(env.items())));envfile.chmod(0o600)
unit=root.name
properties={'DynamicUser':'yes','EnvironmentFile':str(envfile),'LoadCredential':credential,'StateDirectory':unit,'StateDirectoryMode':'0700','WorkingDirectory':str(root/'backend'),'PrivateTmp':'yes','PrivateDevices':'yes','ProtectHome':'yes','ProtectSystem':'strict','NoNewPrivileges':'yes','RestrictSUIDSGID':'yes','LockPersonality':'yes','RestrictAddressFamilies':'AF_UNIX AF_INET AF_INET6','IPAddressDeny':'any','IPAddressAllow':'localhost','MemoryMax':'256M','TasksMax':'16','Nice':'10','TimeoutStartSec':'30','RuntimeMaxSec':'30'}
command=['/usr/bin/systemd-run','--unit='+unit,'--wait','--pipe','--collect',*['--property='+k+'='+v for k,v in properties.items()],str(root/'venv/bin/python'),str(worker)]
with (out/'actual-systemd-profile.log').open('x') as log:r=subprocess.run(command,cwd='/tmp',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},stdout=log,stderr=subprocess.STDOUT,timeout=45)
result={'qualification_unit':unit,'staged_runtime':str(root),'unit_exit':r.returncode,'production_unit_changed':False,'new_permanent_user_created':False,'actual_profile_properties':{k:v for k,v in properties.items() if k!='LoadCredential'},'credential_source':'same effective existing LoadCredential binding; content withheld','production_source_copied_readonly':True,'app_workers_started':False,'envfile_root_mode':'0600'}
(out/'actual-systemd-profile-result.json').write_text(json.dumps(result,indent=2)+'\n')
assert r.returncode==0,'Inspect sanitized qualification log; do not change production service'
print(json.dumps(result))
