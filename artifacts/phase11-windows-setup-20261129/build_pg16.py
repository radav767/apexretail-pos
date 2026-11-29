"""Build checksum-pinned public PG16 only in a new disposable directory; no host install."""
import hashlib,json,os,subprocess,tarfile,tempfile
from pathlib import Path

archive=Path('/tmp/phase11-postgresql-16.16.tar.bz2')
digest='9d5cd8633043b75740d5d59749c6b7365e6aeb53c47098b1a5e80bb18f87881a'
assert hashlib.sha256(archive.read_bytes()).hexdigest()==digest,'Official source checksum mismatch'
root=Path(tempfile.mkdtemp(prefix='apex-phase11-pg16-build-'))
with tarfile.open(archive,'r:bz2') as tar:
    members=tar.getmembers()
    assert len(members)<30000
    for member in members:
        p=Path(member.name)
        assert not p.is_absolute() and '..' not in p.parts and p.parts[0]=='postgresql-16.16'
        assert member.isfile() or member.isdir(),'Links/devices forbidden'
    assert sum(m.size for m in members)<512*1024*1024
    tar.extractall(root,members=members)
    # The runtime's safe tar extraction strips executable modes. Restore only
    # executable bits from this hash-verified, link-free source archive.
    for member in members:
        if member.isfile() and member.mode&0o111:
            (root/member.name).chmod(0o755)
source=root/'postgresql-16.16';prefix=root/'installed'
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','LC_ALL':'C'}
stages=[('configure',['./configure','--prefix='+str(prefix),'--without-readline','--without-icu','--with-openssl'],source),
        ('make',['make','-j2'],source),('install',['make','install'],source),
        ('pgcrypto',['make','-j2'],source/'contrib/pgcrypto'),
        ('pgcrypto-install',['make','install'],source/'contrib/pgcrypto')]
Path('/tmp/phase11-pg16-build-state.json').write_text(json.dumps({'root':str(root),'prefix':str(prefix),'archive_sha256':digest,'synthetic_only':True},indent=2))
for name,command,cwd in stages:
    with (root/(name+'.log')).open('x') as log:
        result=subprocess.run(command,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT)
    if result.returncode:raise RuntimeError(name+' failed; inspect retained private build log')
    print(name+': passed',flush=True)
# Shared tools must be executable by the disposable postgres process, not just root.
root.chmod(0o755)
print(json.dumps({'prefix':str(prefix),'built':True,'production_installed':False}),flush=True)
