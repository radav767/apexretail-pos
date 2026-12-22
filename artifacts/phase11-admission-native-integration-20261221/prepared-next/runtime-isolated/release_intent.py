"""Acyclic reviewed intent; derived activation/marker bytes are never its input."""
import hashlib,json,re
class IntentError(ValueError):pass
FIELDS=frozenset({'version','source_commit','schema_head','code_manifest_sha256','artifact_manifest_sha256','runtime_lock_sha256','public_ring_sha256','configuration_sha256','target_sha256','full_scope_review_sha256','recovery_review_sha256','capability_contract_sha256','modes'})
def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
def intent_sha256(value):
    if type(value) is not dict or set(value)!=FIELDS:raise IntentError('Exact release intent required')
    if value['version']!='phase11-release-intent-v1' or not isinstance(value['source_commit'],str) or not re.fullmatch('[a-f0-9]{40}',value['source_commit']) or not isinstance(value['schema_head'],str) or not re.fullmatch('[a-z][a-z0-9_]{0,62}',value['schema_head']):raise IntentError('Invalid intent identity')
    from app.core.financial_profile import MODE_NAMES
    if type(value['modes']) is not dict or set(value['modes'])!=set(MODE_NAMES) or any(v!='disabled' for v in value['modes'].values()):raise IntentError('Unqualified feature unavailable')
    if type(value['capability_contract_sha256']) is not dict or set(value['capability_contract_sha256'])!=set(MODE_NAMES):raise IntentError('Exact contracts required')
    for v in [value[n] for n in FIELDS if n.endswith('_sha256') and n!='capability_contract_sha256']+list(value['capability_contract_sha256'].values()):
        if type(v) is not str or not re.fullmatch('[a-f0-9]{64}',v):raise IntentError('Invalid intent digest')
    return hashlib.sha256(canonical(value)).hexdigest()
