from dataclasses import asdict,replace
import hashlib,json,unittest
from app.core.financial_profile import ProfileIdentity,MODE_NAMES
from app.core.financial_activation import ActivationTarget,activation_projection,validate_activation
from app.core import checkout_protocol as s
sha=lambda value:hashlib.sha256(value).hexdigest()

class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.identity=ProfileIdentity('a'*40,'b'*64,'c'*64,'d'*64,'e'*64,'p11ay_checkout_abandonment','production','isolated-production-qualification')
        modes={name:'disabled' for name in MODE_NAMES}
        contracts={name:'f'*64 for name in MODE_NAMES}
        profile=s.canonical({'contract_version':'financial-profile-v1',**asdict(self.identity),'modes':modes,'capability_contract_sha256':contracts})
        target=ActivationTarget('1'*64,'2'*64,'3'*64,'4'*64,True)
        activation=activation_projection(sha(profile),self.identity,target)
        self.activation=validate_activation(activation,expected_sha256=sha(activation),profile_raw=profile,expected_identity=self.identity,expected_modes=modes,reviewed_contracts=contracts,supported_qualified_features=frozenset(),target=target)
        self.facts=s.RuntimeFacts(self.identity,'1'*64,'2'*64)
        self.raw=s.projection(self.facts,protocol='admission-required-v2',contract_sha256='5'*64,activation_sha256=sha(activation),profile_sha256=sha(profile))
        self.kw=dict(expected_sha256=sha(self.raw),facts=self.facts,activation=self.activation,admission_contract_sha256='5'*64)
    def test_required_stays_required_when_every_financial_mode_disabled(self):
        result=s.validate_marker(self.raw,**self.kw)
        self.assertTrue(result.admission_required)
        self.assertEqual(self.activation.qualified_features,())
    def test_missing_or_mutated_activation_cannot_fallback(self):
        for activation in [None,replace(self.activation,activation_sha256='0'*64),replace(self.activation,target=replace(self.activation.target,target_sha256='0'*64))]:
            with self.assertRaises(s.ProtocolError):s.validate_marker(self.raw,**{**self.kw,'activation':activation})
    def test_marker_identity_unknown_field_and_duplicate_deny(self):
        for raw in [b'',self.raw+b' ',b'{"protocol":"legacy-reviewed-v1","protocol":"admission-required-v2"}',b'x'*17000]:
            with self.assertRaises(s.ProtocolError):s.validate_marker(raw,**{**self.kw,'expected_sha256':sha(raw)})
        with self.assertRaises(s.ProtocolError):s.validate_marker(self.raw,**{**self.kw,'facts':replace(self.facts,effective_configuration_sha256='0'*64)})
    def test_numeric_json_and_nonfinite_fields_are_bounded_errors(self):
        for number in [b'1',b'1.0',b'NaN',b'Infinity',b'-Infinity',b'9'*5000]:
            raw=b'{"protocol":'+number+b'}'
            with self.subTest(number_length=len(number)):
                with self.assertRaises(s.ProtocolError):
                    s.validate_marker(raw,**{**self.kw,'expected_sha256':sha(raw)})

    def test_legacy_requires_exact_independent_allowlist(self):
        raw=s.projection(self.facts,protocol='legacy-reviewed-v1',contract_sha256='6'*64,activation_sha256=None,profile_sha256=None)
        kw={**self.kw,'expected_sha256':sha(raw),'activation':None}
        with self.assertRaises(s.ProtocolError):s.validate_marker(raw,**kw)
        reviewed=frozenset({(self.identity.source_commit,self.identity.application_code_manifest_sha256,'6'*64)})
        self.assertFalse(s.validate_marker(raw,**kw,reviewed_legacy_sources=reviewed).admission_required)
    def test_current_bytes_must_match_all_independent_pins(self):
        code={'app/a.py':b'synthetic'};assets={'pos/index.html':b'syntheticasset'}
        manifest=lambda files:sha(s.canonical({k:sha(v) for k,v in files.items()}))
        identity=replace(self.identity,application_code_manifest_sha256=manifest(code),artifact_manifest_sha256=manifest(assets),runtime_lock_sha256=sha(b'lock'),effective_public_keyring_sha256=sha(b'public'))
        kw=dict(code_files=code,artifact_files=assets,runtime_lock=b'lock',public_ring=b'public',target_raw=b'target',effective_configuration_raw=b'config')
        self.assertEqual(s.runtime_facts(identity,**kw).target_sha256,sha(b'target'))
        with self.assertRaises(s.ProtocolError):s.runtime_facts(identity,**{**kw,'runtime_lock':b'changed'})

if __name__=='__main__':unittest.main()
