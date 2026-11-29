"""One-shot actual systemd namespace/config qualification; never imports app.main."""
import errno,hashlib,json,os,sys
from pathlib import Path
try:
    assert os.getuid()!=0
    from app.core.config import Settings
    from app.auth.entitlement_keys import load_signing_key,load_public_keyring
    from cryptography.hazmat.primitives import serialization
    import psycopg2
    from sqlalchemy.engine import make_url
    cfg=Settings(_env_file=None)
    assert cfg.app_env=='production' and all(getattr(cfg,k)=='disabled' for k in ['split_checkout_mode','quotation_pricing_mode','business_email_mode','document_delivery_mode'])
    assert cfg.entitlement_signing_key_credential and not cfg.entitlement_signing_key_file and not cfg.entitlement_private_key
    key=Path(os.environ['CREDENTIALS_DIRECTORY'])/cfg.entitlement_signing_key_credential
    assert key.stat().st_uid==os.getuid()
    try:key.chmod(0o600)
    except OSError as e:assert e.errno==errno.EROFS,'Actual readonly credential mount required'
    else:raise AssertionError('Credential mount is writable')
    private=serialization.load_pem_private_key(load_signing_key(cfg).encode(),password=None)
    ring=load_public_keyring(cfg);public=serialization.load_pem_public_key(ring.keys[cfg.entitlement_active_key_id].public_key_pem.encode())
    encode=lambda k:k.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
    assert encode(private.public_key())==encode(public)
    assert hashlib.sha256(Path(cfg.entitlement_public_keyring_file).read_bytes()).hexdigest()=='fae6a7d408cf0d2c6fc650bfab55159e09957ccb046cf7cbe508b462f8ed28cf'
    for path,mode in [(Path(__file__),'ab'),(Path(os.environ['QUALIFICATION_ENV_FILE']),'rb'),(Path(os.environ['QUALIFICATION_BACKUP_SENTINEL']),'rb')]:
        try:
            with path.open(mode):pass
        except PermissionError:pass
        except OSError as e:assert e.errno in [errno.EROFS,errno.EACCES]
        else:raise AssertionError('Protected source/config/backup accessible')
    state=Path(os.environ['STATE_DIRECTORY']);media=state/'media';media.mkdir(mode=0o700)
    p=media/'synthetic-write-probe';p.write_bytes(b'synthetic-only');assert p.read_bytes()==b'synthetic-only'
    url=make_url(cfg.database_url);assert url.database=='apexretail_pos' and url.username=='apex_user' and url.host in ['localhost','127.0.0.1']
    c=psycopg2.connect(dbname=url.database,user=url.username,password=url.password,host=url.host,port=url.port or 5432,connect_timeout=5,options='-c default_transaction_read_only=on -c statement_timeout=10000 -c lock_timeout=2000')
    try:
        c.set_session(readonly=True,isolation_level='REPEATABLE READ')
        with c.cursor() as q:
            q.execute('SHOW transaction_read_only');assert q.fetchone()[0]=='on'
            q.execute('SELECT current_database(),current_user');assert q.fetchone()==('apexretail_pos','apex_user')
            q.execute('SELECT version_num FROM alembic_version');revision=q.fetchone()[0]
    finally:c.rollback();c.close()
    print(json.dumps({'actual_uid':os.getuid(),'python':sys.version.split()[0],'APP_ENV':'production','optional_modes':'disabled','actual_systemd_credential_mount_readonly':True,'effective_existing_signer_matches_production_public_ring':True,'protected_source_config_backup_denials':3,'private_state_media_write':True,'production_database_metadata_readonly':True,'source_revision':revision,'application_workers_started':False,'production_credentials_rotated':False,'provider_actions':False}))
except Exception as error:
    print(json.dumps({'qualification_passed':False,'error_type':type(error).__name__,'details':'withheld; no secret validator/DSN/key output'}));raise SystemExit(1)
