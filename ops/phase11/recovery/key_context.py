"""Prepare a NEW public-only backup context from owner-verified Windows exports.

No private generation/import, production data read, old context overwrite,
provider calls or application credential changes. Real use awaits laptop export.
"""
import argparse,hashlib,json,os,stat,subprocess,time
from pathlib import Path
from datetime import datetime,timezone
from public_recipient import inspect_public,PublicRecipientError
OLD_RECIPIENTS={'3AFF62AEFF5417B73297A5D07E4C1524BABA2793','4447A285D945ECA6A1F93F4A041047039797F95F'}

def validate_native_listing(checked,primary,encryption,now=None):
    """Require actual per-key roles, not uppercase aggregate capabilities.

    A public export cannot attest private-key protection or custody. Those are
    independent Windows agent/pinentry/challenge and recovery-copy gates.
    """
    now=time.time() if now is None else now
    try:
        lines=[line.split(':') for line in checked.splitlines()]
        if any(line[0] in ('sec','ssb') for line in lines):
            raise PublicRecipientError('Secret records forbidden in native public listing')
        pubs=[line for line in lines if line[0]=='pub'];subs=[line for line in lines if line[0]=='sub']
        fprs=[line[9] for line in lines if line[0]=='fpr']
        if len(pubs)!=1 or len(subs)!=1 or fprs!=[primary,encryption]:
            raise PublicRecipientError('Unexpected native public identity')
        for row,usage,algorithms in [(pubs[0],{'s','c'},{'1','3'}),(subs[0],{'e'},{'1','2'})]:
            if row[1] in ('r','e','d','i') or row[2]!='4096' or row[3] not in algorithms or not 0<int(row[5])<=now+300 or not row[6] or int(row[6])<now+30*86400:
                raise PublicRecipientError('Recipient validity/capability window failed')
            # GnuPG lowercase letters describe this key; uppercase letters on
            # the primary summarize all usable keys and must not confer roles.
            capabilities=row[11]
            if 'D' in capabilities or {c for c in capabilities if c.islower()}!=usage:
                raise PublicRecipientError('Exact primary certification/signing and encryption-only subkey required')
        signatures=[row for row in lines if row[0]=='sig']
        if len(signatures)<2 or any(row[1]!='!' for row in signatures):
            raise PublicRecipientError('Valid self-certification/subkey binding required')
    except (IndexError,ValueError) as exc:
        if isinstance(exc,PublicRecipientError):raise
        raise PublicRecipientError('Malformed native public listing') from None

def prepare(raw,primary,encryption,export_sha,destination,synthetic=False):
    facts=inspect_public(raw)
    if facts['primary_fingerprint']!=primary or facts['encryption_fingerprint']!=encryption or facts['public_export_sha256']!=export_sha:
        raise PublicRecipientError('Independent Windows fingerprint/export hash mismatch')
    if primary in OLD_RECIPIENTS:raise PublicRecipientError('New setup must use a new dedicated identity; old keys preserved')
    destination=Path(destination)
    expected='/tmp/apex-phase11-public-test-' if synthetic else '/etc/apexretail/phase11-backup-public/'
    if not str(destination).startswith(expected) or not destination.is_absolute() or '..' in destination.parts:raise PublicRecipientError('Unexpected new context location')
    if not synthetic and os.geteuid()!=0:raise PublicRecipientError('Protected server installation requires root')
    if destination.exists() or destination.is_symlink():raise PublicRecipientError('Refusing existing context or linked destination')
    for parent in destination.parents:
        if not parent.exists():raise PublicRecipientError('Reviewed context parent must already exist')
        s=parent.lstat()
        if parent.is_symlink():raise PublicRecipientError('Linked ancestor forbidden')
        if parent==Path('/tmp') and s.st_uid==0 and s.st_mode&0o1000 and synthetic:continue
        if s.st_uid!=0 or s.st_mode&0o022:raise PublicRecipientError('Protected root-owned ancestors required')
    os.umask(0o077);destination.mkdir(mode=0o700)
    def gpg(args,data=None):
        r=subprocess.run(['/usr/bin/gpg','--no-options','--homedir',str(destination),'--batch','--no-tty','--no-autostart',*args],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
        if r.returncode:raise PublicRecipientError('Native public certificate validation failed; public-only attempt retained')
        return r.stdout
    # Input structural check occurs before any input bytes are persisted.
    gpg(['--import'],raw)
    secret=gpg(['--with-colons','--list-secret-keys']).decode('utf-8')
    if any(line.startswith(('sec:','ssb:')) for line in secret.splitlines()):raise PublicRecipientError('Secret material is forbidden on server')
    checked=gpg(['--with-colons','--with-fingerprint','--with-subkey-fingerprint','--check-sigs',primary]).decode('utf-8')
    validate_native_listing(checked,primary,encryption)
    # Trust only the independently confirmed fingerprint; never --always-trust.
    gpg(['--import-ownertrust'],(primary+':6:\n').encode())
    metadata={**facts,'prepared_utc':datetime.now(timezone.utc).isoformat(),'schema':'apex-public-backup-context-v1','synthetic':synthetic,'private_material_on_server':False,'functional_decryption_verified':False,'full_restore_verified':False,'second_copy_verified':False,'gpg_binary_sha256':hashlib.sha256(Path('/usr/bin/gpg').read_bytes()).hexdigest()}
    with (destination/'public-context.json').open('x') as f:json.dump(metadata,f,indent=2)
    return metadata
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--public-file',required=True);p.add_argument('--primary',required=True);p.add_argument('--encryption',required=True);p.add_argument('--export-sha256',required=True);p.add_argument('--destination',required=True);p.add_argument('--synthetic',action='store_true');a=p.parse_args()
    try:
        path=Path(a.public_file)
        if path.is_symlink() or not path.is_file() or path.stat().st_size>128*1024:raise PublicRecipientError('Bounded regular public file required')
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
        with os.fdopen(fd,'rb') as public:
            if not stat.S_ISREG(os.fstat(public.fileno()).st_mode):raise PublicRecipientError('Regular public file required')
            raw=public.read(128*1024+1)
        result=prepare(raw,a.primary,a.encryption,a.export_sha256,a.destination,a.synthetic)
        print(json.dumps(result,indent=2))
    except Exception as exc:
        print(json.dumps({'prepared':False,'error_type':type(exc).__name__,'detail':'Public-only preparation blocked; no credential/data action'}));raise SystemExit(1)
