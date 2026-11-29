"""Synthetic packet parser tests; never create a real backup identity/key on Linux."""
import base64,unittest
from public_recipient import inspect_public,PublicRecipientError

def packet(tag,body):return bytes([0xc0|tag,255])+len(body).to_bytes(4,'big')+body
def armor(raw):return b'-----BEGIN PGP PUBLIC KEY BLOCK-----\n\n'+base64.b64encode(raw)+b'\n-----END PGP PUBLIC KEY BLOCK-----\n'
def key(timestamp):
    # Structural test fixture only: random-looking modulus is not a usable key.
    return b'\x04'+timestamp.to_bytes(4,'big')+b'\x01'+(4096).to_bytes(2,'big')+b'\x81'*512+b'\x00\x11\x01\x00\x01'
def cert():return packet(6,key(1))+packet(13,b'Synthetic parser fixture')+packet(2,b'synthetic signature bytes')+packet(14,key(2))+packet(2,b'synthetic binding bytes')
class PublicRecipientTests(unittest.TestCase):
 def test_public_structure_and_fingerprints(self):
    result=inspect_public(armor(cert()));self.assertNotEqual(result['primary_fingerprint'],result['encryption_fingerprint']);self.assertEqual(result['packet_count'],5);self.assertFalse(result['private_packets'])
 def test_secret_packets_and_wrong_armor_are_rejected(self):
    for raw in [armor(packet(5,key(1))),armor(cert()+packet(7,key(3))),armor(cert()).replace(b'PUBLIC KEY',b'PRIVATE KEY')]:
      with self.subTest(raw_length=len(raw)),self.assertRaises(PublicRecipientError):inspect_public(raw)
 def test_truncation_compression_partial_length_and_duplicate_keys(self):
    for data in [cert()[:-3],cert()+packet(8,b'compressed'),b'\xc6\xe0',cert()+packet(6,key(3)),packet(6,key(1))]:
      with self.subTest(length=len(data)),self.assertRaises(PublicRecipientError):inspect_public(armor(data))
 def test_resource_bounds_checksum_and_modulus(self):
    for raw in [b'x'*131073,armor(cert()).replace(b'\n-----END',b'\n=AAAA\n-----END'),armor(cert().replace(b'\x10\x00',b'\x08\x00'))]:
      with self.subTest(length=len(raw)),self.assertRaises(PublicRecipientError):inspect_public(raw)
if __name__=='__main__':unittest.main()
