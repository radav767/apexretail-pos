"""Protected local profile. No cloud JWT, passphrase or pairing token is logged."""
import ctypes,hashlib,json,os,re,secrets,stat
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID,uuid4
ORIGINS={'https://pos.apexpos.cloud','https://backoffice.apexpos.cloud'}
class Denied(Exception):pass

def private_path(path,directory=False):
    path=Path(path)
    if path.is_symlink():raise Denied('Protected state may not be a symlink')
    info=path.stat()
    if directory and not stat.S_ISDIR(info.st_mode) or not directory and not stat.S_ISREG(info.st_mode):raise Denied('Protected path has the wrong type')
    if not directory and info.st_nlink!=1:raise Denied('Protected files may not have alternate hard links')
    if os.name=='nt':windows_private(path)
    elif info.st_uid!=os.getuid() or info.st_mode&0o077:raise Denied('Protected state must be accessible only to its user')
    return path.resolve(strict=True)

def windows_private(path):
    """Use native ACL/SID APIs; never infer Windows privacy from POSIX bits."""
    from ctypes import wintypes as W
    adv=ctypes.WinDLL('advapi32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.GetFileAttributesW.argtypes=[W.LPCWSTR];kernel.GetFileAttributesW.restype=W.DWORD
    if kernel.GetFileAttributesW(str(path))&0x400:raise Denied('Protected state may not use a reparse point')
    token=W.HANDLE();kernel.GetCurrentProcess.restype=W.HANDLE
    adv.OpenProcessToken.argtypes=[W.HANDLE,W.DWORD,ctypes.POINTER(W.HANDLE)];adv.OpenProcessToken.restype=W.BOOL
    adv.GetTokenInformation.argtypes=[W.HANDLE,W.DWORD,ctypes.c_void_p,W.DWORD,ctypes.POINTER(W.DWORD)];adv.GetTokenInformation.restype=W.BOOL
    adv.ConvertSidToStringSidW.argtypes=[ctypes.c_void_p,ctypes.POINTER(W.LPWSTR)];adv.ConvertSidToStringSidW.restype=W.BOOL
    adv.GetNamedSecurityInfoW.argtypes=[W.LPWSTR,W.DWORD,W.DWORD,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(ctypes.c_void_p)];adv.GetNamedSecurityInfoW.restype=W.DWORD
    adv.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes=[ctypes.c_void_p,W.DWORD,W.DWORD,ctypes.POINTER(W.LPWSTR),ctypes.POINTER(W.DWORD)];adv.ConvertSecurityDescriptorToStringSecurityDescriptorW.restype=W.BOOL
    kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    kernel.CloseHandle.argtypes=[W.HANDLE];kernel.CloseHandle.restype=W.BOOL
    if not adv.OpenProcessToken(kernel.GetCurrentProcess(),8,ctypes.byref(token)):raise Denied('Cannot verify local owner')
    sid_text=W.LPWSTR();descriptor=ctypes.c_void_p();sddl=W.LPWSTR()
    try:
        required=W.DWORD();adv.GetTokenInformation(token,1,None,0,ctypes.byref(required));buffer=ctypes.create_string_buffer(required.value)
        if not adv.GetTokenInformation(token,1,buffer,required,ctypes.byref(required)):raise Denied('Cannot verify local owner')
        sid=ctypes.cast(buffer,ctypes.POINTER(ctypes.c_void_p))[0]
        if not adv.ConvertSidToStringSidW(sid,ctypes.byref(sid_text)):raise Denied('Cannot verify local owner')
        if adv.GetNamedSecurityInfoW(str(path),1,5,None,None,None,None,ctypes.byref(descriptor))!=0:raise Denied('Cannot inspect protected ACL')
        if not adv.ConvertSecurityDescriptorToStringSecurityDescriptorW(descriptor,1,5,ctypes.byref(sddl),None):raise Denied('Cannot inspect protected ACL')
        validate_sddl(sddl.value,sid_text.value)
    finally:
        for pointer in [sid_text,descriptor,sddl]:
            if pointer:kernel.LocalFree(ctypes.cast(pointer,ctypes.c_void_p))
        kernel.CloseHandle(token)

def validate_sddl(sddl,current_sid):
    owner=re.match(r'^O:(.*?)(?=(?:G|D|S):|$)',sddl)
    if not owner or owner[1] not in {current_sid,'SY','BA'} or 'D:' not in sddl:raise Denied('Protected state ownership/ACL cannot be verified')
    entries=re.findall(r'\(([^()]*)\)',sddl)
    allowed={current_sid,'SY','BA'};current_allowed=False
    for entry in entries:
        pieces=entry.split(';')
        if len(pieces)!=6 or pieces[0] not in {'A','D'}:raise Denied('Unsupported protected ACL; review it locally')
        if pieces[0]=='A':
            if pieces[5] not in allowed:raise Denied('Protected state grants access outside the local user/administrators/system')
            current_allowed|=pieces[5]==current_sid
    if not current_allowed:raise Denied('Protected state needs an explicit local-user ACL')

@dataclass(frozen=True)
class Profile:
    root:Path
    company_id:str
    branch_id:str
    device_id:str
    assignment_revision:int
    pairing_id:str
    pairing_sha256:str
    origins:tuple
    backend_origin:str
    allowed_queues:tuple
    port:int
    cert:Path
    key:Path
    state:Path

def load_profile(file):
    file=private_path(file);root=private_path(file.parent,True)
    if file.stat().st_size>16384:raise Denied('Local profile exceeds resource bound')
    data=json.loads(file.read_text())
    if data.get('contract_version')!='desktop-print-profile-v1' or data.get('enabled') is not True:raise Denied('Local bridge is disabled; complete approved commissioning')
    required={'contract_version','enabled','company_id','branch_id','device_id','assignment_revision','pairing_id','pairing_sha256','origins','backend_origin','allowed_queues','port','cert','key','state'}
    if set(data)!=required:raise Denied('Unknown local profile fields; preserve the original file')
    for field in ['company_id','branch_id','device_id','pairing_id']:data[field]=str(UUID(data[field]))
    if type(data['assignment_revision']) is not int or data['assignment_revision']<1 or not re.fullmatch(r'[a-f0-9]{64}',data['pairing_sha256']):raise Denied('Invalid paired register profile')
    if not isinstance(data['origins'],list) or not data['origins'] or not set(data['origins'])<=ORIGINS or data['backend_origin'] not in ORIGINS:raise Denied('Exact approved first-party HTTPS origins are required')
    queues=data['allowed_queues']
    if not isinstance(queues,list) or len(queues)>200 or len(set(queues))!=len(queues) or any(not isinstance(q,str) or not 1<=len(q)<=200 or any(ord(c)<32 for c in q) for q in queues):raise Denied('Invalid local queue allowlist')
    if type(data['port']) is not int or not 1024<=data['port']<=65535:raise Denied('Invalid loopback port')
    for field in ['cert','key','state']:
        name=Path(data[field])
        if name.is_absolute() or len(name.parts)!=1 or str(name) in {'.','..'}:raise Denied('Protected paths must remain within the dedicated profile')
        data[field]=private_path(root/name,field=='state')
    return Profile(root,*(data[k] for k in ['company_id','branch_id','device_id','assignment_revision','pairing_id','pairing_sha256']),tuple(data['origins']),data['backend_origin'],tuple(queues),data['port'],data['cert'],data['key'],data['state'])

def initialize(root,company,branch,device,revision):
    """Explicit local installation only. No token is returned/printed."""
    root=Path(root);root.mkdir(mode=0o700,parents=False,exist_ok=False);private_path(root,True);secret=secrets.token_urlsafe(32)
    data={'contract_version':'desktop-print-profile-v1','enabled':False,'company_id':str(UUID(company)),'branch_id':str(UUID(branch)),'device_id':str(UUID(device)),'assignment_revision':int(revision),'pairing_id':str(uuid4()),'pairing_sha256':hashlib.sha256(secret.encode()).hexdigest(),'origins':sorted(ORIGINS),'backend_origin':'https://pos.apexpos.cloud','allowed_queues':[],'port':17443,'cert':'localhost.crt','key':'localhost.key','state':'state'}
    for name,value in [('pairing.secret',secret+'\n'),('profile.json',json.dumps(data,indent=2)+'\n')]:
        fd=os.open(root/name,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,'w') as stream:stream.write(value)
    (root/'state').mkdir(mode=0o700)
    return root/'profile.json'
