"""Current source permissions for original committed recovery, never a grant.

Caller must refresh canonical actor/register/custom-role authority first and
recheck after all blocking operations and before acknowledgement commit. No
subscription/mode/lease-expiry evaluation belongs in this historical gate.
"""
from fastapi import HTTPException
from app.printing.service import permit


def require_terminal_permission(actor, purpose):
    if purpose == 'offline-manager':
        from app.shifts.service import ShiftService
        if not ShiftService._can_manage_shifts(actor):
            raise HTTPException(403, 'Current shift management permission required for original recovery')
    elif purpose == 'commerce-order':
        # BusinessService.order(...,settle=True) applies this even on its
        # historical already-settled replay branch, including quotations.
        permit(actor, 'orders_settle')
    elif purpose not in {'legacy-online', 'split-capture', 'offline-auto'}:
        raise HTTPException(409, 'Unknown original terminal source')
