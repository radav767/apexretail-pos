"""Configuration tests, no sockets/DB or actual provider credential use."""
import asyncio,contextlib,io,sys,unittest
from unittest.mock import patch
from cryptography.fernet import Fernet
from app.core.config import Settings

class SMTPSettingsTests(unittest.TestCase):
    def values(self):return dict(database_url='postgresql://synthetic@localhost/unreachable',jwt_secret='synthetic-configuration-only-not-runtime',app_env='production',business_email_mode='smtp',business_email_key=Fernet.generate_key().decode(),business_email_smtp_host='smtp.example.invalid',business_email_smtp_username='fixture-user',business_email_smtp_password='fixture-password',business_email_sender='sender@example.invalid',_env_file=None)
    def test_complete_production_smtp_configuration_does_not_enable_a_sink(self):
        settings=Settings(**self.values());self.assertEqual(settings.business_email_mode,'smtp')
        self.assertNotIn('fixture-password',repr(settings))
    def test_missing_credentials_key_sender_and_tls_never_pass(self):
        for name,value in [('business_email_key',None),('business_email_key','invalid'),('business_email_smtp_host',None),('business_email_smtp_username',None),('business_email_smtp_password',None),('business_email_sender',None),('business_email_smtp_security','plain'),('business_email_sender','sender@example.invalid\nBcc: bad')]:
            with self.subTest(name=name),self.assertRaises(ValueError):Settings(**{**self.values(),name:value})
    def test_production_still_cannot_promote_test_sink(self):
        with self.assertRaises(ValueError):Settings(**{**self.values(),'business_email_mode':'sink'})
    def test_worker_import_and_missing_approval_never_start_delivery(self):
        from app.communications import worker
        with patch.object(sys,'argv',['business-email-worker']),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:worker.main()
        self.assertEqual(caught.exception.code,2)
        with self.assertRaises(RuntimeError):worker.configured_transport(Settings(**{**self.values(),'business_email_mode':'disabled'}))
        def no_factory():raise AssertionError('No approval must not even open a worker DB session')
        with self.assertRaises(PermissionError):asyncio.run(worker.once(no_factory,transport=None,box=None,origin='https://backoffice.apexpos.cloud'))

if __name__=='__main__':unittest.main()
