"""Fixed backend policy provider assembly, not a posting grant.

Only protected backend startup may call install_provider; no HTTP inputs or
app settings can select/change bootstrap pins. No fallback on any missing fact.
"""
import hashlib,json
from types import MappingProxyType
from pathlib import Path
from sqlalchemy import text
from fastapi import HTTPException
from app.core.financial_activation import read_protected_bytes,validate_activation,ActivationTarget
from app.core.financial_profile import ProfileIdentity,MODE_NAMES
from app.core.checkout_protocol import runtime_facts,validate_marker
from app.sales.checkout_admission_v2 import QualifiedPolicy
from financial_release_binding import read_public
from release_intent import canonical,intent_sha256

CONFIG_FIELDS=('app_env','split_checkout_mode','collection_refund_mode','split_collection_refund_mode','purchase_terms_mode','quotation_pricing_mode')
def configuration_bytes(settings):
    value={name:getattr(settings,name) for name in CONFIG_FIELDS}
    if value['app_env']!='production' or any(value[n]!='disabled' for n in MODE_NAMES):raise ValueError('Qualified production feature unavailable')
    return canonical(value)

def verify_database_activation(row,*,identity,activation,marker_sha256,config_sha256,intent_sha256_value):
    if row is None or row['protocol']!='admission-required-v2' or row.get('synthetic') is not False or row.get('database_name')!='apexretail_pos':raise ValueError('Mandatory sticky activation unavailable')
    expected=dict(profile_sha256=activation.profile_sha256,activation_sha256=activation.activation_sha256,release_marker_sha256=marker_sha256,source_commit=identity.source_commit,schema_head=identity.schema_head,code_sha256=identity.application_code_manifest_sha256,artifact_sha256=identity.artifact_manifest_sha256,runtime_lock_sha256=identity.runtime_lock_sha256,public_ring_sha256=identity.effective_public_keyring_sha256,configuration_sha256=config_sha256,plan_sha256=intent_sha256_value,full_scope_review_sha256=activation.target.full_scope_review_sha256)
    if any(row.get(k)!=v for k,v in expected.items()):raise ValueError('Sticky release identity differs')

def install_provider(bootstrap_path,bootstrap_sha256,*,settings):
    """Called once from fixed protected startup; missing wiring stays closed."""
    raw=read_protected_bytes(bootstrap_path,isolated=False)
    if hashlib.sha256(raw).hexdigest()!=bootstrap_sha256:raise ValueError('Protected bootstrap differs')
    value=json.loads(raw)
    # Strict complete bootstrap prevents accidental forward-compatible defaults.
    fields={'identity','intent','root','code_files','artifact_files','runtime_lock','profile','profile_sha256','activation','activation_sha256','marker','marker_sha256','admission_contract_sha256'}
    if type(value) is not dict or set(value)!=fields:raise ValueError('Exact protected bootstrap required')
    identity=ProfileIdentity(**value['identity'])
    if identity.environment_class!='production':raise ValueError('Production runtime identity required')
    pinned=json.loads(canonical(value)) # private detached copy, not caller state
    async def provider(db):
        try:
            if hashlib.sha256(read_protected_bytes(bootstrap_path,isolated=False)).hexdigest()!=bootstrap_sha256:raise ValueError('Protected bootstrap retired')
            import inspect
            code_root=Path(pinned['root'])
            if Path(inspect.getfile(type(settings))).resolve(strict=True)!=(code_root/'backend/app/core/config.py').resolve(strict=True):raise ValueError('Executing settings source differs')
            if Path(__file__).resolve(strict=True)!=(code_root/'backend/app/core/runtime_financial_policy.py').resolve(strict=True):raise ValueError('Executing policy source differs')
            if not {'backend/app/core/config.py','backend/app/core/runtime_financial_policy.py'} <= set(pinned['code_files']):raise ValueError('Executing files absent from manifest')
            config=configuration_bytes(settings);intent=pinned['intent'];intent_pin=intent_sha256(intent)
            observed=(await db.execute(text("SELECT current_database() AS database_name,current_setting('port') AS port,(SELECT version_num FROM alembic_version) AS schema_head"))).mappings().one()
            target=canonical({'database':observed['database_name'],'port':observed['port'],'schema_head':observed['schema_head']})
            if observed['database_name']!='apexretail_pos' or observed['port']!='5432' or observed['schema_head']!=identity.schema_head:raise ValueError('Actual target differs')
            def relative(name):
                if type(name) is not str or name.startswith('/') or any(p in {'','.','..'} for p in name.split('/')):raise ValueError('Unsafe manifest membership')
                return Path(pinned['root'])/name
            def manifest(names):
                if type(names) is not list or not 1<=len(names)<=10000 or len(set(names))!=len(names):raise ValueError('Invalid manifest membership')
                result={};size=0
                for name in names:
                    data=read_public(relative(name),isolated=False);size+=len(data)
                    if size>128*1024*1024:raise ValueError('Manifest resource bound')
                    result[name]=data
                return result
            # Effective Settings supplies the actual PUBLIC ring FILE path. No
            # inline/deprecated signing key, private key or secret is observed.
            ring_path=settings.entitlement_public_keyring_file
            if not ring_path:raise ValueError('Effective public FILE ring required')
            facts=runtime_facts(identity,code_files=manifest(pinned['code_files']),artifact_files=manifest(pinned['artifact_files']),runtime_lock=read_public(relative(pinned['runtime_lock']),isolated=False),public_ring=read_public(ring_path,isolated=False),target_raw=target,effective_configuration_raw=config)
            pairs={'source_commit':identity.source_commit,'schema_head':identity.schema_head,'code_manifest_sha256':identity.application_code_manifest_sha256,'artifact_manifest_sha256':identity.artifact_manifest_sha256,'runtime_lock_sha256':identity.runtime_lock_sha256,'public_ring_sha256':identity.effective_public_keyring_sha256,'configuration_sha256':facts.effective_configuration_sha256,'target_sha256':facts.target_sha256}
            if any(intent.get(k)!=v for k,v in pairs.items()):raise ValueError('Actual runtime intent differs')
            profile=read_protected_bytes(pinned['profile'],isolated=False)
            if hashlib.sha256(profile).hexdigest()!=pinned['profile_sha256']:raise ValueError('Profile differs')
            activation=validate_activation(read_protected_bytes(pinned['activation'],isolated=False),expected_sha256=pinned['activation_sha256'],profile_raw=profile,expected_identity=identity,expected_modes=intent['modes'],reviewed_contracts=intent['capability_contract_sha256'],supported_qualified_features=frozenset(),target=ActivationTarget(facts.target_sha256,facts.effective_configuration_sha256,intent_pin,intent['full_scope_review_sha256'],False))
            policy=validate_marker(read_protected_bytes(pinned['marker'],isolated=False),expected_sha256=pinned['marker_sha256'],facts=facts,activation=activation,admission_contract_sha256=pinned['admission_contract_sha256'])
            row=(await db.execute(text('SELECT * FROM pos_checkout_protocol_activations ORDER BY generation DESC LIMIT 1'))).mappings().one_or_none()
            verify_database_activation(row,identity=identity,activation=activation,marker_sha256=pinned['marker_sha256'],config_sha256=facts.effective_configuration_sha256,intent_sha256_value=intent_pin)
            return QualifiedPolicy(activation.profile_sha256,policy.admission_required)
        except Exception:
            # Bounded public reason, no settings/path/key/database details.
            raise HTTPException(503,'Protected financial runtime qualification unavailable') from None
    from app.sales.checkout_admission_registry import _assemble_once
    _assemble_once(provider)
