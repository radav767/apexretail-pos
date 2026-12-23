"""NEW private-only cluster/config; all output containing secrets stays protected."""
from pathlib import Path
import json,subprocess,os,hashlib
repo=Path(__file__).resolve().parents[2];out=Path(__file__).resolve().parent
state=json.loads((out/'environment.json').read_text());root=Path(state['root']);private=root/'private';source=Path(state['source']);runtime=state['runtime']
assert root.name.startswith('apexpos-operator-20261223-') and root.resolve()==root and root.parent==Path('/tmp')
# Key creation is conventional library use, staging-only; never reads any production key.
key_script=r'''
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization,hashes
from cryptography import x509
from cryptography.x509.oid import NameOID
import datetime,json,secrets,hashlib,os,ipaddress,sys
root=Path(sys.argv[1]);private=root/'private';now=datetime.datetime.now(datetime.timezone.utc)
def save(path,data,mode=0o600):
 path.write_bytes(data);path.chmod(mode)
entitlement=serialization.load_pem_private_key((private/'staging-entitlement.pem').read_bytes(),password=None) if (private/'staging-entitlement.pem').exists() else rsa.generate_private_key(public_exponent=65537,key_size=3072)
save(private/'staging-entitlement.pem',entitlement.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
public=entitlement.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode()
ring={'version':1,'max_token_lifetime_seconds':43200,'max_offline_grace_seconds':259200,'keys':[{'kid':'phase11-operator-staging-20261223','public_key_pem':public}]}
save(root/'staging-public-keyring.json',(json.dumps(ring,indent=2)+'\n').encode(),0o644)
ca_key=rsa.generate_private_key(public_exponent=65537,key_size=3072);ca_name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'ApexPOS staging CA '+root.name[-8:])])
ca=x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(minutes=5)).not_valid_after(now+datetime.timedelta(days=7)).add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True).add_extension(x509.KeyUsage(digital_signature=False,content_commitment=False,key_encipherment=False,data_encipherment=False,key_agreement=False,key_cert_sign=True,crl_sign=True,encipher_only=None,decipher_only=None),critical=True).sign(ca_key,hashes.SHA256())
tls_key=rsa.generate_private_key(public_exponent=65537,key_size=3072);subject=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'localhost')])
cert=x509.CertificateBuilder().subject_name(subject).issuer_name(ca_name).public_key(tls_key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(minutes=5)).not_valid_after(now+datetime.timedelta(days=7)).add_extension(x509.SubjectAlternativeName([x509.DNSName('localhost'),x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),critical=False).add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True).add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]),critical=False).sign(ca_key,hashes.SHA256())
save(private/'staging-ca.key',ca_key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
save(private/'localhost.key',tls_key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
save(private/'localhost.pem',cert.public_bytes(serialization.Encoding.PEM),0o600)
save(root/'staging-ca.cer',ca.public_bytes(serialization.Encoding.DER),0o644)
save(root/'staging-ca.pem',ca.public_bytes(serialization.Encoding.PEM),0o644)
credentials={'owner_email':'operator@example.com','owner_password':secrets.token_urlsafe(24),'owner_pin':str(secrets.randbelow(10000)).zfill(4),'reviewer_email':'reviewer@example.com','reviewer_password':secrets.token_urlsafe(24)}
save(private/'login.json',(json.dumps(credentials,indent=2)+'\n').encode())
config={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':str(private),'TMPDIR':str(private),'PYTHONPATH':str(root/'source/backend'),'PYTHONDONTWRITEBYTECODE':'1','APP_ENV':'production','DATABASE_URL':f'postgresql+asyncpg://apex_user@/phase11_operator_synthetic?host={private}/socket&port=55461','JWT_SECRET':secrets.token_urlsafe(48),'ENTITLEMENT_SIGNING_KEY_FILE':str(private/'staging-entitlement.pem'),'ENTITLEMENT_PUBLIC_KEYRING_FILE':str(root/'staging-public-keyring.json'),'ENTITLEMENT_ACTIVE_KEY_ID':'phase11-operator-staging-20261223','BACKOFFICE_ORIGIN':'https://localhost:18443','PRODUCT_IMAGE_ROOT':str(private/'media')}
for name in ['SPLIT_CHECKOUT_MODE','COLLECTION_REFUND_MODE','SPLIT_COLLECTION_REFUND_MODE','PURCHASE_TERMS_MODE','QUOTATION_PRICING_MODE','BUSINESS_EMAIL_MODE','DOCUMENT_EMAIL_MODE','DOCUMENT_DELIVERY_MODE','DISPATCH_MODE','ACCOUNTING_PREPARATION_MODE','DESKTOP_PRINT_MODE']:config[name]='disabled'
save(private/'environment.json',(json.dumps(config,indent=2)+'\n').encode())
public_config={k:v for k,v in config.items() if k!='JWT_SECRET'}
identity={'public_environment':public_config,'protected_config_sha256':hashlib.sha256((private/'environment.json').read_bytes()).hexdigest(),'public_ring_sha256':hashlib.sha256((root/'staging-public-keyring.json').read_bytes()).hexdigest(),'tls_ca_sha256':ca.fingerprint(hashes.SHA256()).hex(),'tls_ca_windows_thumbprint':ca.fingerprint(hashes.SHA1()).hex().upper(),'certificate_expires':cert.not_valid_after_utc.isoformat(),'staging_only':True,'production_keys_read_or_changed':False}
(root/'staging-identity.json').write_text(json.dumps(identity,indent=2)+'\n')
'''
keypath=root/'create_staging_identity.py';keypath.write_text(key_script)
subprocess.run([runtime,str(keypath),str(root)],env={'PATH':'/usr/bin:/bin','HOME':'/tmp','PYTHONDONTWRITEBYTECODE':'1'},check=True)
for directory in [private,private/'socket',private/'media']:
 directory.mkdir(exist_ok=True);os.chown(directory,65534,65534);directory.chmod(0o700)
for path in private.iterdir():
 os.chown(path,65534,65534)
pg=private/'postgres';assert not pg.exists()
clean={'PATH':'/usr/bin:/bin','HOME':str(private)}
with (private/'initdb.log').open('w') as log:
 result=subprocess.run(['/usr/sbin/runuser','-u','nobody','--','/usr/lib/postgresql/14/bin/initdb','-D',str(pg),'-U','operator_migrator','--auth-local=trust','--auth-host=reject','--encoding=UTF8','--locale=C'],env=clean,stdout=log,stderr=subprocess.STDOUT)
assert result.returncode==0,'New-cluster initdb failed; inspect private initdb.log'
with (pg/'postgresql.conf').open('a') as f:f.write("\nlisten_addresses = ''\nport = 55461\nunix_socket_directories = '"+str(private/'socket')+"'\nunix_socket_permissions = 0700\nmax_connections = 30\n")
subprocess.run(['/usr/sbin/runuser','-u','nobody','--','/usr/lib/postgresql/14/bin/pg_ctl','-D',str(pg),'-l',str(private/'postgres.log'),'-w','start'],env=clean,check=True,stdout=subprocess.DEVNULL)
psql=['/usr/lib/postgresql/14/bin/psql','-X','-h',str(private/'socket'),'-p','55461','-U','operator_migrator','-d','postgres','-v','ON_ERROR_STOP=1']
for sql in ['CREATE ROLE apex_user LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;','CREATE DATABASE phase11_operator_synthetic OWNER apex_user;']:
 subprocess.run(psql+['-c',sql],env=clean,check=True,stdout=subprocess.DEVNULL)
env=json.loads((private/'environment.json').read_text())
# Exact committed migrations, new empty database only; never stamp or rewrite a guard.
with (private/'migration.log').open('w') as log:
 result=subprocess.run(['/usr/sbin/runuser','-u','nobody','--','/usr/bin/env','-i',*[f'{k}={v}' for k,v in env.items()],runtime,'-m','alembic','upgrade','head'],cwd=source/'backend',env=clean,stdout=log,stderr=subprocess.STDOUT)
identity=json.loads((root/'staging-identity.json').read_text());identity['migration_exit_code']=result.returncode;identity['migration_log_sha256']=hashlib.sha256((private/'migration.log').read_bytes()).hexdigest();(out/'staging-identity.json').write_text(json.dumps(identity,indent=2)+'\n')
assert result.returncode==0,'New database migrations failed; inspect private migration.log, no stamp/bypass permitted'
print('New private synthetic database migrated with unchanged committed migration chain; staging identity prepared',flush=True)
