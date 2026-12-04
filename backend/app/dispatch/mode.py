"""Unfinished optional dispatch posting stays unavailable outside isolated tests."""
from fastapi import HTTPException
from app.core.config import get_settings

def require_posting():
    settings=get_settings()
    if getattr(settings,'dispatch_mode','disabled')!='test' or settings.app_env!='test':
        raise HTTPException(503,'Dispatch posting is not release-qualified; retain original fulfillment requests')
