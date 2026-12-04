"""Actual OS adapters; submitted is not paper output or printer readiness."""
import hashlib,json,os,re,shutil,subprocess,sys,tempfile
from pathlib import Path
class Unavailable(Exception):pass
class Uncertain(Exception):pass

def queue_id(name):return hashlib.sha256(('apexpos-desktop-queue-v1:'+name).encode()).hexdigest()
class CupsSpooler:
    def __init__(self,state_dir,run=subprocess.run):
        self.state_dir=Path(state_dir);self.run=run;self.lp=shutil.which('lp',path='/usr/bin:/bin');self.lpstat=shutil.which('lpstat',path='/usr/bin:/bin')
    def enumerate(self):
        if not self.lpstat or not self.lp:raise Unavailable('CUPS client tools are not installed')
        try:result=self.run([self.lpstat,'-e'],env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},capture_output=True,timeout=5,check=False)
        except (OSError,subprocess.TimeoutExpired):raise Unavailable('The local CUPS service is unavailable') from None
        if result.returncode:raise Unavailable('The local CUPS service did not enumerate queues')
        text=result.stdout.decode('utf-8','strict')
        names=text.splitlines()
        if len(names)>200 or any(not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,119}',name) for name in names):raise Unavailable('Unsupported local CUPS queue names; review the OS configuration')
        return [{'id':queue_id(name),'name':name,'spooler':'cups','device_status':'unknown'} for name in names]
    def submit(self,name,raw,job_id):
        if not self.lp or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,119}',name):raise Unavailable('The approved local CUPS queue is unavailable')
        file=None
        try:
            with tempfile.NamedTemporaryFile(prefix='apex-print-',dir=self.state_dir,delete=False) as stream:file=Path(stream.name);stream.write(raw);stream.flush();os.fsync(stream.fileno())
            try:result=self.run([self.lp,'-d',name,'-t','ApexPOS '+job_id,'-o','raw','--',str(file)],env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},capture_output=True,timeout=10,check=False)
            except (OSError,subprocess.TimeoutExpired):raise Uncertain('OS submission outcome is unknown; inspect the original job') from None
            if result.returncode:raise Uncertain('OS submission was not confirmed; inspect the original job')
            # This is the spooler's opaque receipt, not a device confirmation.
            reference=result.stdout.decode('utf-8','replace').strip()
            if not reference or len(reference)>240 or any(ord(c)<32 for c in reference):raise Uncertain('OS submission receipt is unavailable')
            return reference
        finally:
            if file is not None:file.unlink(missing_ok=True)
class WindowsSpooler:
    def __init__(self,state_dir,run=subprocess.run):self.state_dir=Path(state_dir);self.run=run
    def call(self,*args,timeout=10):
        if os.name!='nt':raise Unavailable('Windows spooler is not available on this operating system')
        script=Path(__file__).with_name('windows_worker.py')
        try:r=self.run([sys.executable,'-I',str(script),*args],capture_output=True,timeout=timeout,check=False)
        except (OSError,subprocess.TimeoutExpired):raise Uncertain('Windows spooler outcome is unknown; inspect the original job') from None
        if r.returncode:raise Uncertain('Windows spooler did not confirm this request')
        try:return json.loads(r.stdout)
        except (ValueError,UnicodeError):raise Uncertain('Windows spooler receipt was invalid') from None
    def enumerate(self):
        try:result=self.call('enumerate',timeout=5)
        except Uncertain:raise Unavailable('Windows queue enumeration is unavailable; no output was requested') from None
        if not isinstance(result,list) or len(result)>200 or any(not isinstance(name,str) or not name or len(name)>240 or any(ord(c)<32 for c in name) for name in result):raise Unavailable('Windows queue enumeration is unavailable')
        return [{'id':queue_id(name),'name':name,'spooler':'windows','device_status':'unknown'} for name in result]
    def submit(self,name,raw,job_id):
        file=None
        try:
            with tempfile.NamedTemporaryFile(prefix='apex-print-',dir=self.state_dir,delete=False) as stream:file=Path(stream.name);stream.write(raw);stream.flush();os.fsync(stream.fileno())
            result=self.call('submit',name,str(file),job_id)
            if not isinstance(result.get('spool_id'),int) or result['spool_id']<=0:raise Uncertain('Windows queue did not return a job identifier')
            return 'windows:'+str(result['spool_id'])
        finally:
            if file is not None:file.unlink(missing_ok=True)
