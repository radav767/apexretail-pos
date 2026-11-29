"""Bounded public-only OpenPGP input inspection before invoking native GnuPG.

Qualified input is the Windows ceremony's RSA4096 version4 certificate. No
secret packet, compressed/encrypted payload, partial length or native key import
is accepted by this parser. It never writes input or prints key material.
"""
import base64,binascii,hashlib,re
MAX_PUBLIC_BYTES=128*1024
class PublicRecipientError(ValueError):pass

def inspect_public(raw):
    if not isinstance(raw,bytes) or not 1<=len(raw)<=MAX_PUBLIC_BYTES:
        raise PublicRecipientError('Public export exceeds supported size')
    try:lines=raw.decode('ascii').strip().splitlines()
    except UnicodeDecodeError:raise PublicRecipientError('ASCII public armor required') from None
    if not lines or lines[0]!='-----BEGIN PGP PUBLIC KEY BLOCK-----' or lines[-1]!='-----END PGP PUBLIC KEY BLOCK-----':
        raise PublicRecipientError('Only an armored public certificate is accepted')
    content=lines[1:-1]
    while content and content[0].startswith(('Version:','Comment:')):content.pop(0)
    if not content or content.pop(0)!='':raise PublicRecipientError('Invalid public armor header')
    encoded=[];crc=None
    for line in content:
        if line.startswith('='):
            if crc is not None:raise PublicRecipientError('Duplicate armor checksum')
            crc=line[1:];continue
        if crc is not None or not re.fullmatch(r'[A-Za-z0-9+/]+={0,2}',line):raise PublicRecipientError('Invalid public armor data')
        encoded.append(line)
    try:data=base64.b64decode(''.join(encoded),validate=True)
    except binascii.Error:raise PublicRecipientError('Invalid public armor encoding') from None
    if crc is not None:
        try:declared=base64.b64decode(crc,validate=True)
        except binascii.Error:raise PublicRecipientError('Invalid public armor checksum') from None
        value=0xB704CE
        for byte in data:
            value^=byte<<16
            for _ in range(8):
                value<<=1
                if value&0x1000000:value^=0x1864CFB
        if declared!=(value&0xffffff).to_bytes(3,'big'):raise PublicRecipientError('Public armor checksum mismatch')
    packets=[];offset=0
    while offset<len(data):
        first=data[offset];offset+=1
        if not first&128:raise PublicRecipientError('Invalid packet header')
        if first&64:
            tag=first&63
            if offset>=len(data):raise PublicRecipientError('Truncated packet length')
            length=data[offset];offset+=1
            if length<192:pass
            elif length<224:
                if offset>=len(data):raise PublicRecipientError('Truncated packet length')
                length=((length-192)<<8)+data[offset]+192;offset+=1
            elif length==255:
                if offset+4>len(data):raise PublicRecipientError('Truncated packet length')
                length=int.from_bytes(data[offset:offset+4],'big');offset+=4
            else:raise PublicRecipientError('Partial packet lengths are unsupported')
        else:
            tag=(first>>2)&15;length_bytes=[1,2,4,0][first&3]
            if not length_bytes or offset+length_bytes>len(data):raise PublicRecipientError('Indeterminate/truncated packet length')
            length=int.from_bytes(data[offset:offset+length_bytes],'big');offset+=length_bytes
        if tag in (5,7):raise PublicRecipientError('Secret key packets are forbidden')
        if tag not in (2,6,13,14,17):raise PublicRecipientError('Unsupported packet type in public certificate')
        if length<1 or offset+length>len(data):raise PublicRecipientError('Truncated public packet')
        packets.append((tag,data[offset:offset+length]));offset+=length
        if len(packets)>32:raise PublicRecipientError('Public packet count exceeds bound')
    primaries=[body for tag,body in packets if tag==6];subs=[body for tag,body in packets if tag==14]
    if not packets or packets[0][0]!=6 or len(primaries)!=1 or len(subs)!=1:
        raise PublicRecipientError('Exactly one primary and encryption subkey required')
    fingerprints=[]
    for body in [primaries[0],subs[0]]:
        if len(body)<12 or body[0]!=4 or body[5] not in (1,2,3):raise PublicRecipientError('Qualified RSA version4 keys required')
        bits=int.from_bytes(body[6:8],'big')
        if bits!=4096:raise PublicRecipientError('Qualified RSA4096 keys required')
        pos=8+(bits+7)//8
        if pos+2>len(body):raise PublicRecipientError('Truncated RSA modulus')
        if not body[8]&0x80 or not body[pos-1]&1:raise PublicRecipientError('Invalid RSA modulus encoding')
        exponent_bits=int.from_bytes(body[pos:pos+2],'big');pos+=2
        if exponent_bits<2 or exponent_bits>32 or pos+(exponent_bits+7)//8!=len(body):raise PublicRecipientError('Invalid RSA exponent')
        # OpenPGP v4 fingerprint uses SHA1 as an identifier, not authentication.
        fingerprints.append(hashlib.sha1(b'\x99'+len(body).to_bytes(2,'big')+body,usedforsecurity=False).hexdigest().upper())
    if fingerprints[0]==fingerprints[1]:raise PublicRecipientError('Distinct primary/subkey required')
    return {'primary_fingerprint':fingerprints[0],'encryption_fingerprint':fingerprints[1],
            'public_export_sha256':hashlib.sha256(raw).hexdigest(),'packet_count':len(packets),'private_packets':False}
