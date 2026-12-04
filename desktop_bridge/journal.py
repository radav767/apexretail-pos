"""Private durable attempt ownership: exact recovery, never automatic resubmission."""
import hashlib,json,os,sqlite3,threading
from contextlib import contextmanager
from pathlib import Path
class Conflict(Exception):pass
class Journal:
    def __init__(self,path):
        self.path=Path(path);self.lock=threading.RLock()
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        created=False
        try:
            fd=os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,'O_NOFOLLOW',0),0o600);os.close(fd);created=True
        except FileExistsError:pass
        if self.path.is_symlink():raise Conflict('Journal may not be a symlink')
        if os.name!='nt' and (self.path.stat().st_mode&0o077 or self.path.parent.stat().st_mode&0o077):raise Conflict('Journal and state directory must be private')
        self.lock_fd=os.open(str(self.path)+'.lock',os.O_CREAT|os.O_RDWR|getattr(os,'O_NOFOLLOW',0),0o600)
        try:
            if os.name=='nt':
                import msvcrt
                if os.fstat(self.lock_fd).st_size==0:os.write(self.lock_fd,b'0')
                os.lseek(self.lock_fd,0,0);msvcrt.locking(self.lock_fd,msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.lock_fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            os.close(self.lock_fd);self.lock_fd=None;raise Conflict('Another bridge owns this journal; do not start a second worker') from None
        try:
            with self.connect() as db:
                if not created:
                    names={row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    if not {'meta','attempts'}<=names:raise Conflict('Unknown existing database; preserve it without creating a new queue')
                db.executescript("""CREATE TABLE IF NOT EXISTS meta(version INTEGER NOT NULL CHECK(version=1));
                INSERT INTO meta SELECT 1 WHERE NOT EXISTS(SELECT 1 FROM meta);
                CREATE TABLE IF NOT EXISTS attempts(job_id TEXT NOT NULL,claim_hash TEXT NOT NULL,attempt_id TEXT NOT NULL UNIQUE,request_sha256 TEXT NOT NULL,authority_json TEXT NOT NULL,raw_data BLOB NOT NULL,raw_sha256 TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('reserved','submitting','submitted','uncertain','not_submitted')),spool_reference TEXT,PRIMARY KEY(job_id,claim_hash));
                CREATE TRIGGER IF NOT EXISTS preserve_attempt BEFORE UPDATE OF job_id,claim_hash,attempt_id,request_sha256,authority_json,raw_data,raw_sha256 ON attempts BEGIN SELECT RAISE(ABORT,'Original attempt payload is immutable'); END;
                CREATE TRIGGER IF NOT EXISTS preserve_attempt_delete BEFORE DELETE ON attempts BEGIN SELECT RAISE(ABORT,'Original attempt evidence is retained'); END;""")
                if db.execute('SELECT version FROM meta').fetchall()!=[(1,)]:raise Conflict('Unknown journal version; preserve state for review')
                # A restart never guesses whether an OS invocation happened.
                db.execute("UPDATE attempts SET state='uncertain' WHERE state='submitting'")
                db.execute("UPDATE attempts SET state='not_submitted' WHERE state='reserved'")
        except BaseException:
            self.close();raise
    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path,timeout=10)
        try:
            db.execute('PRAGMA foreign_keys=ON');db.execute('PRAGMA synchronous=FULL')
            with db:yield db
        finally:db.close()
    def close(self):
        if getattr(self,'lock_fd',None) is not None:os.close(self.lock_fd);self.lock_fd=None
    def reserve(self,authority,raw,request_sha256):
        key=(authority['job_id'],authority['claim_hash']);sha=hashlib.sha256(raw).hexdigest();encoded=json.dumps(authority,sort_keys=True,separators=(',',':'))
        with self.lock,self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            first=db.execute('SELECT raw_sha256,authority_json FROM attempts WHERE job_id=? ORDER BY rowid LIMIT 1',(key[0],)).fetchone()
            if first:
                original=json.loads(first[1]);fields=['company_id','branch_id','device_id','assignment_revision','pairing_id','payload_hash','printer_id']
                if first[0]!=sha or any(original.get(k)!=authority.get(k) for k in fields):raise Conflict('Original job output/assignment is immutable across authorized attempts')
            row=db.execute('SELECT attempt_id,request_sha256,raw_sha256,authority_json,state,spool_reference FROM attempts WHERE job_id=? AND claim_hash=?',key).fetchone()
            if row:
                if row[:4]!=(authority['attempt_id'],request_sha256,sha,encoded):raise Conflict('Original attempt bytes/identity differ; retain both requests for review')
                return {'attempt_id':row[0],'status':row[4],'spool_reference':row[5],'output_sha256':sha,'physical_output_confirmed':False},False
            db.execute('INSERT INTO attempts VALUES(?,?,?,?,?,?,?,?,?)',(*key,authority['attempt_id'],request_sha256,encoded,raw,sha,'reserved',None));return {'attempt_id':authority['attempt_id'],'status':'reserved','spool_reference':None,'output_sha256':sha,'physical_output_confirmed':False},True
    def state(self,attempt,state,reference=None):
        with self.lock,self.connect() as db:
            row=db.execute('SELECT state,spool_reference FROM attempts WHERE attempt_id=?',(attempt,)).fetchone()
            if row is None:raise Conflict('Unknown original attempt')
            allowed={'reserved':{'submitting','not_submitted'},'submitting':{'submitted','uncertain'},'submitted':set(),'uncertain':set(),'not_submitted':set()}
            if state==row[0] and reference!=row[1]:raise Conflict('Original OS receipt cannot be rewritten')
            if state!=row[0] and state not in allowed[row[0]]:raise Conflict('Attempt cannot be reopened or resubmitted')
            db.execute('UPDATE attempts SET state=?,spool_reference=? WHERE attempt_id=?',(state,reference,attempt))
    def original(self,attempt):
        with self.connect() as db:
            row=db.execute('SELECT raw_data,raw_sha256 FROM attempts WHERE attempt_id=?',(attempt,)).fetchone()
            if row is None or hashlib.sha256(row[0]).hexdigest()!=row[1]:raise Conflict('Original persisted output integrity differs; nothing is regenerated')
            return row[0]
    def history(self,authority,recover=False):
        with self.connect() as db:
            rows=db.execute('SELECT attempt_id,state,spool_reference,raw_sha256,authority_json,raw_data,claim_hash FROM attempts WHERE job_id=? ORDER BY rowid LIMIT 20',(authority['job_id'],)).fetchall()
        result=[]
        for attempt,state,reference,sha,encoded,raw,claim_hash in rows:
            original=json.loads(encoded)
            if any(original.get(k)!=authority.get(k) for k in ['company_id','branch_id','device_id','payload_hash']):raise Conflict('Retained output belongs to different source/context')
            if hashlib.sha256(raw).hexdigest()!=sha:raise Conflict('Original persisted output integrity differs')
            result.append({'attempt_id':attempt,'claim_hash':claim_hash,'status':state,'spool_reference':reference,'output_sha256':sha,'original_assignment_revision':original['assignment_revision'],'physical_output_confirmed':False})
        value={'attempts':result,'physical_output_confirmed':False}
        if recover and rows:
            import base64
            value['raw_data_base64']=base64.b64encode(rows[0][5]).decode();value['output_sha256']=rows[0][3]
        return value
    def selected(self):
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS selection(id INTEGER PRIMARY KEY CHECK(id=1),printer_id TEXT NOT NULL)');row=db.execute('SELECT printer_id FROM selection WHERE id=1').fetchone();return row[0] if row else None
    def select(self,printer):
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS selection(id INTEGER PRIMARY KEY CHECK(id=1),printer_id TEXT NOT NULL)');db.execute('INSERT INTO selection VALUES(1,?) ON CONFLICT(id) DO UPDATE SET printer_id=excluded.printer_id',(printer,))
