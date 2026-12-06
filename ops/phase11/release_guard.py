"""Uninstalled Phase11 owner-only migration guard; no service/config/data restore actions.

Production execution requires protected, hash-bound evidence and actual writer fence.
Rehearsal is restricted to a private Unix socket and synthetic database prefix.
"""
import argparse,fcntl,hashlib,json,os,re,stat,subprocess,sys,selectors,signal,time
from datetime import datetime,timezone,timedelta
from pathlib import Path
from alembic.config import Config
from alembic.script import ScriptDirectory
from snapshot import capture,compare,PreservationError
START='p10a_platform_management';HEAD='p11at_print_bridge_grants'
class GateError(RuntimeError):pass

def need(condition,message):
    if not condition:raise GateError(message)

def protected(path,private=False):
    path=Path(path);info=path.lstat()
    need(not path.is_symlink() and info.st_uid==0 and not info.st_mode&0o022,'Unprotected path')
    if private:need(not info.st_mode&0o077,'Private root-only evidence required')
    for parent in path.absolute().parents:
        info=parent.lstat()
        if parent==Path('/tmp') and info.st_uid==0 and info.st_mode&stat.S_ISVTX:continue
        need(not parent.is_symlink() and info.st_uid==0 and not info.st_mode&0o022,'Unprotected ancestor')

def load(path,digest=None):
    protected(path,True);raw=Path(path).read_bytes()
    need(len(raw)<=8*1024*1024,'Evidence resource bound exceeded')
    if digest:need(hashlib.sha256(raw).hexdigest()==digest,'Evidence hash mismatch')
    return json.loads(raw)

def check_clearance(plan,clearance,production,now=None):
    now=now or datetime.now(timezone.utc);expires=datetime.fromisoformat(clearance['expires_at'])
    need(expires.tzinfo is not None and now<expires<=now+timedelta(minutes=15),'Bounded unexpired clearance required')
    need(bool(re.fullmatch('[a-f0-9]{40}',plan['commit'])),'Exact source commit required')
    for field in ['commit','database','manifest_sha256']:
        need(clearance.get(field)==plan.get(field),'Clearance binding mismatch')
    need(clearance.get('sales_paused') is True,'Genuine write-pause clearance required')
    need(type(clearance.get('open_shifts')) is int and clearance['open_shifts']>=0,'Explicit open-shift count required')
    need(clearance.get('queue_policy')=='retain-and-replay-original-context-v1','Retained original-queue protocol required')
    need(bool(re.fullmatch('[a-f0-9]{64}',str(clearance.get('device_queue_inventory_sha256','')))),'Device/queue inventory binding required')
    need(clearance.get('revocations_must_survive') is True,'Revocation preservation required')
    need(clearance.get('synthetic') is (not production),'Synthetic evidence is forbidden in production')

def payload(plan):
    root=Path(plan['payload']);protected(root)
    manifest=root/'PAYLOAD.sha256';protected(manifest)
    need(hashlib.sha256(manifest.read_bytes()).hexdigest()==plan['manifest_sha256'],'Pinned manifest mismatch')
    expected=set()
    for line in manifest.read_text().splitlines():
        digest,name=line.split('  ',1);rel=Path(name)
        need(not rel.is_absolute() and '..' not in rel.parts and name not in expected,'Unsafe/duplicate payload path')
        need(bool(re.fullmatch('[a-f0-9]{64}',digest)),'Invalid payload hash')
        p=root/rel;protected(p);need(p.is_file(),'Regular payload file required')
        need(hashlib.sha256(p.read_bytes()).hexdigest()==digest,'Payload content changed');expected.add(name)
    need(not any(p.is_symlink() for p in root.rglob('*')),'Payload symlinks forbidden')
    actual={str(p.relative_to(root)) for p in root.rglob('*') if p.is_file() and p!=manifest}
    need(actual==expected,'Unexpected/missing payload files')
    # The runner, snapshot implementation and migration interpreter are externally pinned.
    for field in ['runner','snapshot','owner_worker','python']:
        need(field in plan and field+'_sha256' in plan,'Pinned '+field+' identity required')
        p=Path(plan[field]);protected(p)
        need(hashlib.sha256(p.read_bytes()).hexdigest()==plan[field+'_sha256'],'Pinned executable mismatch')
    need(Path(plan['runner']).resolve()==Path(__file__).resolve(),'Wrong runner identity')
    need(Path(plan['snapshot']).resolve()==Path(__file__).with_name('snapshot.py').resolve(),'Wrong snapshot identity')
    need(Path(plan['owner_worker']).resolve()==Path(__file__).with_name('owner_worker.py').resolve(),'Wrong owner worker identity')
    return root

def recovery(plan):
    proof=load(plan['recovery_review'],plan['recovery_review_sha256'])
    need(proof.get('commit')==plan['commit'] and proof.get('database')==plan['database'],'Recovery release binding mismatch')
    policy=plan.get('recovery_policy','independent-v1')
    if policy=='one-vps-hostinger-v1':
        need(proof.get('policy')==policy,'Explicit one-VPS recovery policy binding required')
        for field in ['consistent_backup_verified','same_host_restore_verified','config_media_recovery_verified','provider_availability_verified','reviewed']:
            need(proof.get(field) is True,'Reviewed one-VPS backup/restore evidence required')
        need(proof.get('synthetic') is False,'Synthetic restore cannot authorize production')
        receipts={name:load(proof[name+'_receipt'],proof[name+'_sha256']) for name in ['accepted_scope','backup','restore','config_media','provider']}
        scope=receipts['accepted_scope']
        need(scope.get('policy')==policy and scope.get('offserver_recovery_deferred') is True and scope.get('same_host_limitations_accepted') is True,'Explicit accepted scope/limitations required')
        backup=receipts['backup'];restored=receipts['restore']
        need(backup.get('database')==plan['database'] and backup.get('consistent_snapshot_verified') is True,'Consistent production database backup required')
        need(backup.get('final_predeployment_recovery_point') is True and backup.get('write_pause_verified') is True,'Fresh write-pause backup required; live rehearsal capture is insufficient')
        digest=backup.get('database_dump_sha256','')
        need(bool(re.fullmatch('[a-f0-9]{64}',digest)),'Actual backup digest required')
        need(bool(re.fullmatch('[a-f0-9]{64}',str(backup.get('config_media_archive_sha256','')))),'Actual configuration/media archive digest required')
        need(restored.get('source_dump_sha256')==digest and restored.get('scope')=='same-host' and restored.get('all_original_controls_match') is True,'Matching genuine same-host restore required')
        need(restored.get('production_overwritten') is False and restored.get('application_workers_started') is False,'Isolated restore must not overwrite production or start workers')
        need(receipts['config_media'].get('archive_sha256')==backup.get('config_media_archive_sha256') and receipts['config_media'].get('all_file_hashes_match') is True,'Matching configuration/media restore required')
        need(receipts['provider'].get('provider_availability_recorded') is True,'Existing provider availability evidence required')
        # This branch records weaker accepted disaster-recovery coverage honestly;
        # it does not relax clearance, writer/DDL fences or preservation checks.
        return
    need(policy=='independent-v1','Unknown recovery policy')
    for field in ['custody_verified','offhost_readback_verified','independent_restore_verified','config_media_recovery_verified','reviewed']:
        need(proof.get(field) is True,'Genuine reviewed recovery evidence required')
    need(proof.get('synthetic') is False,'Synthetic restore cannot authorize production')
    # Review attestation must bind actual immutable receipts; it is not created here.
    for name in ['custody','offhost','restore','config_media']:
        load(proof[name+'_receipt'],proof[name+'_sha256'])

def full_scope_acceptance(plan):
    """The user's full-scope correction forbids an old limited-release plan."""
    need(plan.get('release_scope')=='phase11-full-a-m','Full original Phase11 scope required; limited release is superseded')
    review=load(plan['full_scope_review'],plan['full_scope_review_sha256'])
    need(review.get('commit')==plan['commit'] and review.get('reviewed') is True,'Exact full-scope acceptance review required')
    need(review.get('synthetic') is False,'A synthetic full-scope review cannot authorize production')
    need(review.get('super_admin_commissioning')=='deferred_closed','Super Admin must remain deferred and closed')
    counts={'A':12,'B':13,'C':12,'D':11,'E':8,'F':9,'G':3,'H':3,'I':4,'J':3,'K':5,'L':5,'M':5}
    required={f'{phase}{number:02}' for phase,count in counts.items() for number in range(1,count+1)}
    rows=review.get('requirements',[])
    need(isinstance(rows,list) and len(rows)==len(required) and {r.get('id') for r in rows}==required,'Every original requirement must have one acceptance record')
    for row in rows:
        if row['id']=='F09':
            # Postdeployment checks cannot honestly be completed before cutover.
            # Permit only that remaining stage; actual bounded clearance is
            # independently rechecked before and throughout migration below.
            receipt=load(row['receipt'],row['sha256'])
            need(row.get('status') in ['A','U'] and receipt.get('requirement_id')=='F09' and receipt.get('predeployment_actions_accepted') is True
                and receipt.get('remaining_stage')=='postdeployment_checks_only'
                and receipt.get('postdeployment_checks_defined') is True,'Operational clearance cannot be replaced by pending devices/queues or invented postchecks')
            continue
        need(row.get('status')=='A','Unaccepted/test-only/missing/blocked feature cannot authorize deployment')
        receipt=load(row['receipt'],row['sha256'])
        need(receipt.get('requirement_id')==row['id'] and receipt.get('qualified_for_real_use') is True,'Requirement-specific real-use qualification required')
        need(receipt.get('requested_behavior_accepted') is True and receipt.get('test_only_substitute') is False,'Sinks/exports/previews/disabled posting cannot substitute for requested acceptance')

def write_private(path,data):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'w') as f:json.dump(data,f,indent=2,default=str);f.flush();os.fsync(f.fileno())


class OwnerSession:
    """Root owns evidence/clearance; the fixed worker alone holds owner DB rights."""
    def __init__(self, plan, production, out):
        self.plan=plan;self.production=production;self.out=out;self.process=None;self.log=None

    def request(self, value):
        raw=json.dumps(value,separators=(',', ':')).encode()+b'\n'
        need(len(raw)<=8*1024*1024,'Owner request resource bound exceeded')
        need(self.process is not None and self.process.poll() is None,'Owner worker unavailable')
        self.process.stdin.write(raw);self.process.stdin.flush()
        result=bytearray();deadline=time.monotonic()+300
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout,selectors.EVENT_READ)
            while True:
                remaining=deadline-time.monotonic()
                need(remaining>0,'Owner snapshot timeout; preserve state and inspect private evidence')
                need(selector.select(remaining),'Owner snapshot timeout; preserve state')
                block=os.read(self.process.stdout.fileno(),65536)
                need(bool(block),'Owner worker closed unexpectedly; inspect private evidence')
                result.extend(block)
                need(len(result)<=128*1024*1024,'Owner response resource bound exceeded')
                if b'\n' in block:
                    need(result.endswith(b'\n') and result.count(b'\n')==1,'Invalid owner framing')
                    reply=json.loads(result)
                    need(isinstance(reply,dict),'Invalid owner response')
                    need('error' not in reply,'Owner worker blocked: '+str(reply.get('error','unknown')))
                    return reply

    def __enter__(self):
        self.log=(self.out/'owner-worker.log').open('x');os.chmod(self.log.name,0o600)
        command=['/usr/sbin/runuser','-u','postgres','--','/usr/bin/env','-i',
                 'PATH=/usr/local/bin:/usr/bin:/bin','HOME=/tmp','PYTHONDONTWRITEBYTECODE=1',
                 self.plan['python'],self.plan['owner_worker']]
        try:
            self.process=subprocess.Popen(command,cwd='/tmp',stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                          stderr=self.log,start_new_session=True)
            self.before=self.request({'operation':'start','connection':{
                'scope':'production' if self.production else 'rehearsal',
                **{key:self.plan[key] for key in ['database','socket','port']}}})['snapshot']
            return self
        except BaseException:
            self.__exit__(*sys.exc_info());raise

    def capture(self, columns):
        return self.request({'operation':'capture','columns':columns})['snapshot']

    def __exit__(self, *_):
        if self.process is not None:
            if self.process.stdin:
                try:self.process.stdin.close()
                except (BrokenPipeError,OSError):pass
            try:self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid,signal.SIGTERM)
                try:self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(self.process.pid,signal.SIGKILL);self.process.wait(timeout=5)
            if self.process.stdout:self.process.stdout.close()
        if self.log:self.log.close()


def owner_migration(plan, root, env, log, timeout):
    # Both rehearsal and production use the production owner principal. Never
    # widen pg_ident/HBA or grant root/application ownership to make a test pass.
    command=['/usr/sbin/runuser','-u','postgres','--','/usr/bin/env','-i',
             *[f'{key}={value}' for key,value in env.items()],plan['python'],'-m','alembic',
             'upgrade',plan['_target_revision']]
    process=subprocess.Popen(command,cwd=root/'backend',env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},
                             stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    try:
        return process.wait(timeout=timeout)
    except BaseException:
        if process.poll() is None:
            os.killpg(process.pid,signal.SIGTERM)
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=5)
        raise

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True);p.add_argument('--plan-sha256',required=True);p.add_argument('--clearance',required=True);p.add_argument('--output',required=True);p.add_argument('--rehearse',action='store_true');p.add_argument('--interrupt-after',type=int);a=p.parse_args()
    need(os.geteuid()==0,'Protected owner runner requires root')
    plan=load(a.plan,a.plan_sha256);production=not a.rehearse
    need(plan['start']==START and plan['head']==HEAD,'Unexpected release revisions')
    check_clearance(plan,load(a.clearance),production)
    root=payload(plan);out=Path(a.output);protected(out,True);need(out.is_dir(),'Private output directory required')
    if production:
        need(plan['database']=='apexretail_pos' and plan['socket']=='/var/run/postgresql' and plan['port']==5432,'Wrong production connection')
        need(a.interrupt_after is None,'Fault injection forbidden in production');full_scope_acceptance(plan);recovery(plan)
        for unit in ['apexpos.service','apexpos-health.timer','apexpos-health.service']:
            r=subprocess.run(['/usr/bin/systemctl','is-active',unit],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
            need(r.returncode in (3,4) and r.stdout.strip() in ('inactive','failed','unknown'),'Production writers/watchdog must be stopped through approved workflow')
        lock=Path('/run/lock/apexpos-production-deploy.lock')
    else:
        need(plan['database'].startswith('apex_phase11_release_') and plan['socket'].startswith('/tmp/apex-phase11-release-pg-') and plan['port']==55443,'Only isolated synthetic database allowed')
        lock=out/'rehearsal.lock'
    fd=os.open(lock,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600);protected(lock,True)
    with os.fdopen(fd,'a') as lockfile:
        fcntl.flock(lockfile,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with OwnerSession(plan,production,out) as owner:
            before=owner.before
            need(before['app_role'] is not None and before['app_role']['connect'] is False and before['app_role']['schema_create'] is False,'App connection/DDL fence required')
            need(before['open_shifts']==load(a.clearance)['open_shifts'],'Open-shift inventory changed')
            write_private(out/'before.json',before)
            cfg=Config(str(root/'backend/alembic.ini'));cfg.set_main_option('script_location',str(root/'backend/migrations'));graph=ScriptDirectory.from_config(cfg)
            ordered=list(reversed(list(graph.iterate_revisions(HEAD,START))));ids=[r.revision for r in ordered]
            need(before['revision'] in [START,*ids],'Unknown starting/interrupted revision')
            # Capture current data at each attempt; never overwrite newer rows with old baseline.
            start=0 if before['revision']==START else ids.index(before['revision'])+1
            need(plan['ordered_revisions']==ids,'Pinned migration sequence changed')
            env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'test' if a.rehearse else 'production','JWT_SECRET':'isolated-migration-import-only-secret-not-runtime-credentials','DATABASE_URL':f'postgresql+asyncpg://postgres@/{plan["database"]}?host={plan["socket"]}&port={plan["port"]}'}
            completed=[]
            for i,revision in enumerate(ids[start:]):
                current_clearance=load(a.clearance);check_clearance(plan,current_clearance,production)
                remaining=(datetime.fromisoformat(current_clearance['expires_at'])-datetime.now(timezone.utc)).total_seconds()
                need(remaining>1,'Clearance too close to expiry for another migration')
                # Capture table/column scope from this attempt, preserving all current revocations.
                with (out/f'{i:02d}-migration.log').open('x') as log:
                    os.chmod(log.name,0o600)
                    result=owner_migration({**plan,'_target_revision':revision},root,env,log,min(180,remaining))
                need(result==0,'Migration failed; preserve state and resume forward only')
                after=owner.capture(before['columns']);compare(before,after);need(after['revision']==revision,'Revision mismatch')
                completed.append(revision);write_private(out/f'{i:02d}-preserved.json',{'revision':revision,'preserved':True})
                if a.interrupt_after is not None and len(completed)==a.interrupt_after:
                    write_private(out/'interrupted.json',{'completed':completed,'schema':revision,'downgrade_allowed':False});return 75
            after=owner.capture(before['columns']);compare(before,after);need(after['revision']==HEAD,'Final head mismatch')
            write_private(out/'complete.json',{'commit':plan['commit'],'head':HEAD,'completed':completed,'preserved':True,'deployment_performed':False})
            print('Guarded migrations/preservation passed; no application switch or data restore performed')
    return 0
if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as exc:
        detail=str(exc) if isinstance(exc,(GateError,PreservationError)) else type(exc).__name__
        print('BLOCKED: '+detail+'; inspect private evidence; no downgrade/restore performed',file=sys.stderr);raise SystemExit(1)
