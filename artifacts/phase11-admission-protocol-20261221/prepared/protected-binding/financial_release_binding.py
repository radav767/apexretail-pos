"""Fail-closed protected preflight; no mode grants, SQL or operational changes.

Runtime/schema observers MUST be fixed protected coordinator implementations,
never callbacks/paths selected by request or by an activation descriptor.
"""
from dataclasses import dataclass
import hashlib,json,os,stat
from pathlib import Path
from app.core.financial_profile import ProfileIdentity
from app.core.financial_activation import ActivationTarget,validate_activation,read_protected_bytes
from app.core.checkout_protocol import runtime_facts,validate_marker

class BindingError(ValueError):pass

def need(test):
    if not test:raise BindingError('Protected financial release binding unavailable')

def digest(raw):return hashlib.sha256(raw).hexdigest()

def read_public(path,*,isolated,limit=8*1024*1024):
    """Actual root-custody regular bytes via stable no-follow descriptor chain."""
    path=Path(path);need(path.is_absolute() and '..' not in path.parts)
    flags=os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW
    fd=os.open('/',flags|os.O_DIRECTORY)
    try:
        for index,name in enumerate(path.parts[1:]):
            last=index==len(path.parts)-2
            child=os.open(name,flags|(os.O_NONBLOCK if last else os.O_DIRECTORY),dir_fd=fd)
            os.close(fd);fd=child
            info=os.fstat(fd)
            sticky=isolated and path.parts[:index+2]==('/','tmp') and info.st_uid==0 and bool(info.st_mode&stat.S_ISVTX)
            need(info.st_uid==0 and (sticky or not info.st_mode&0o022))
            if not last:need(stat.S_ISDIR(info.st_mode));continue
            need(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and 0<=info.st_size<=limit)
            raw=b''
            while len(raw)<=limit:
                chunk=os.read(fd,min(65536,limit+1-len(raw)))
                if not chunk:break
                raw+=chunk
            after=os.fstat(fd)
            need(len(raw)<=limit and (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns))
            return raw
        raise BindingError('Regular public file required')
    finally:os.close(fd)

@dataclass(frozen=True)
class RuntimeObservation:
    """Observer derives effective config/target and ring independently of plan."""
    target_raw:bytes
    effective_configuration_raw:bytes
    effective_public_ring_raw:bytes

@dataclass(frozen=True)
class ReleaseBinding:
    recheck:object
    read_actual_schema:object
    head:str
    def verify_actual_schema(self,revision):
        # Caller string alone cannot establish actual schema.
        actual=self.read_actual_schema()
        need(type(actual) is dict and actual.get('revision')==self.head==revision)
        self.recheck()

def preflight_financial_binding(plan,root,production,*,load,protected,observe_runtime=None,read_actual_schema=None,expected_plan_sha256=None):
    need(callable(observe_runtime) and callable(read_actual_schema))
    # Existing protected caller verifies plan hash/custody/full-scope/clearance/
    # recovery. These checks ADD requirements, never replace those gates.
    protected(root)
    spec=plan.get('financial_binding');need(type(spec) is dict)
    fields={'identity','code_files','artifact_files','runtime_lock','marker','marker_sha256','profile','profile_sha256','activation','activation_sha256','modes','contracts','admission_contract_sha256','target_sha256','effective_configuration_sha256','plan_sha256','full_scope_review_sha256'}
    need(set(spec)==fields)
    need(type(expected_plan_sha256) is str and len(expected_plan_sha256)==64 and spec['plan_sha256']==expected_plan_sha256)
    need(spec['full_scope_review_sha256']==plan.get('full_scope_review_sha256'))
    identity=ProfileIdentity(**spec['identity'])
    need(identity.source_commit==plan['commit'] and identity.schema_head==plan['head'])
    isolated=not production
    need(identity.environment_class==('production' if production else 'isolated-production-qualification'))
    def relative(name):
        need(type(name) is str and name and not name.startswith('/') and all(p not in {'','.','..'} for p in name.split('/')))
        return Path(root)/name
    def manifest(names):
        need(type(names) is list and 1<=len(names)<=10000 and len(set(names))==len(names))
        result={};total=0
        for name in names:
            raw=read_public(relative(name),isolated=isolated);total+=len(raw)
            need(total<=128*1024*1024);result[name]=raw
        return result
    def recheck():
        observation=observe_runtime()
        need(type(observation) is RuntimeObservation)
        facts=runtime_facts(identity,code_files=manifest(spec['code_files']),artifact_files=manifest(spec['artifact_files']),runtime_lock=read_public(relative(spec['runtime_lock']),isolated=isolated),public_ring=observation.effective_public_ring_raw,target_raw=observation.target_raw,effective_configuration_raw=observation.effective_configuration_raw)
        need(facts.target_sha256==spec['target_sha256'] and facts.effective_configuration_sha256==spec['effective_configuration_sha256'])
        target=ActivationTarget(facts.target_sha256,facts.effective_configuration_sha256,spec['plan_sha256'],spec['full_scope_review_sha256'],isolated)
        profile=read_protected_bytes(spec['profile'],isolated=isolated)
        need(digest(profile)==spec['profile_sha256'])
        activation=validate_activation(read_protected_bytes(spec['activation'],isolated=isolated),expected_sha256=spec['activation_sha256'],profile_raw=profile,expected_identity=identity,expected_modes=spec['modes'],reviewed_contracts=spec['contracts'],supported_qualified_features=frozenset(),target=target)
        policy=validate_marker(read_protected_bytes(spec['marker'],isolated=isolated),expected_sha256=spec['marker_sha256'],facts=facts,activation=activation,admission_contract_sha256=spec['admission_contract_sha256'])
        need(policy.admission_required and not activation.qualified_features)
        return policy
    recheck()
    return ReleaseBinding(recheck,read_actual_schema,identity.schema_head)
