"""No mode promotion: lead wires the explicit new disabled-by-default setting."""
from cryptography.fernet import Fernet
from .smtp_transport import SMTPConfig

def configured(settings):
    if getattr(settings,'document_email_mode','disabled')!='smtp' or settings.business_email_mode!='smtp':raise ValueError('Document email is explicitly disabled')
    key=settings.business_email_key
    if not key:raise ValueError('Protected document email encryption required')
    config=SMTPConfig(settings.business_email_smtp_host,settings.business_email_smtp_port,settings.business_email_smtp_security,settings.business_email_sender,settings.business_email_smtp_username.get_secret_value(),settings.business_email_smtp_password.get_secret_value())
    return config,Fernet(key.get_secret_value().encode())
