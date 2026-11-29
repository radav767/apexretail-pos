"""Regression for GUI profile qualification; listing fixtures are not real keys."""
import unittest
from key_context import validate_native_listing
from public_recipient import PublicRecipientError

NOW=1806508800
PRIMARY='A'*40
SUBKEY='B'*40
def record(kind,**values):
    fields=['']*13;fields[0]=kind
    for index,value in values.items():fields[int(index)]=str(value)
    return ':'.join(fields)
def profile(primary_caps='scESC',sub_caps='e'):
    return '\n'.join([
        record('pub',**{'1':'u','2':4096,'3':1,'5':NOW-60,'6':NOW+365*86400,'11':primary_caps}),
        record('fpr',**{'9':PRIMARY}),record('uid',**{'1':'u'}),record('sig',**{'1':'!'}),
        record('sub',**{'1':'u','2':4096,'3':1,'5':NOW-60,'6':NOW+365*86400,'11':sub_caps}),
        record('fpr',**{'9':SUBKEY}),record('sig',**{'1':'!'})])

class NativeProfileTests(unittest.TestCase):
    def test_exact_primary_and_encryption_subkey(self):
        validate_native_listing(profile(),PRIMARY,SUBKEY,NOW)
    def test_aggregate_uppercase_cannot_substitute_for_own_roles(self):
        for pub,sub in [('cSC','e'),('SC','e'),('scESC','E'),('scESC','sE')]:
            with self.subTest(pub=pub,sub=sub),self.assertRaises(PublicRecipientError):
                validate_native_listing(profile(pub,sub),PRIMARY,SUBKEY,NOW)
    def test_additional_usage_disabled_or_wrong_algorithms_rejected(self):
        bad=[profile('scaESC'),profile('sceESC'),profile(sub_caps='es'),profile(sub_caps='ea'),profile('scESCD')]
        bad+=[profile().replace('pub:u:4096:1:','pub:u:4096:2:'),profile().replace('sub:u:4096:1:','sub:u:4096:3:')]
        for listing in bad:
            with self.subTest(listing=listing),self.assertRaises(PublicRecipientError):
                validate_native_listing(listing,PRIMARY,SUBKEY,NOW)
    def test_identity_shape_validity_and_signatures_fail_closed(self):
        good=profile()
        bad=[good+'\n'+record('sub'),good+'\n'+record('sec'),good.replace(PRIMARY,'C'*40),
             good.replace('sig:!','sig:-'),good.replace('pub:u:','pub:r:'),
             good.replace(str(NOW+365*86400),str(NOW+86400)),
             good.replace(str(NOW-60),str(NOW+600)),good.replace('4096','3072'),
             good.replace(str(NOW-60),'not-an-integer'), 'pub:u:4096:1']
        for listing in bad:
            with self.subTest(listing=listing),self.assertRaises(PublicRecipientError):
                validate_native_listing(listing,PRIMARY,SUBKEY,NOW)

if __name__=='__main__':unittest.main()
