import unittest
from release_intent import intent_sha256,IntentError,FIELDS
from app.core.financial_profile import MODE_NAMES
class IntentTests(unittest.TestCase):
    def setUp(self):
        self.value={n:'a'*64 for n in FIELDS}
        self.value.update(version='phase11-release-intent-v1',source_commit='b'*40,schema_head='p11ba_checkout_protocol',modes={n:'disabled' for n in MODE_NAMES},capability_contract_sha256={n:'c'*64 for n in MODE_NAMES})
    def test_order_independent_digest(self):self.assertEqual(intent_sha256(self.value),intent_sha256(dict(reversed(list(self.value.items())))))
    def test_derived_activation_or_marker_pins_do_not_belong_in_intent(self):
        for field in ['activation_sha256','marker_sha256','plan_sha256']:
            with self.assertRaises(IntentError):intent_sha256({**self.value,field:'d'*64})
    def test_mode_cannot_promote_itself(self):
        for mode in ['qualified','test']:
            with self.assertRaises(IntentError):intent_sha256({**self.value,'modes':{**self.value['modes'],MODE_NAMES[0]:mode}})
    def test_review_change_alters_intent(self):
        self.assertNotEqual(intent_sha256(self.value),intent_sha256({**self.value,'recovery_review_sha256':'d'*64}))
if __name__=='__main__':unittest.main()
