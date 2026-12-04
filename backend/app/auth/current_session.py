"""Fresh credential authority at service wait/finalization boundaries.

No request/proof/queue format changes and no credential locks across domain
waits. Managed browser retirement and opaque POS retirement must be observed
independently of the account's global epoch. Legacy credentials retain their
existing purpose/epoch policy; a missing managed session is never invented.
"""
from datetime import datetime,timezone
from fastapi import HTTPException
from sqlalchemy import select,or_,exists
from app.models import BusinessSession,User,Employee,PosSession,Device,EmployeeDeviceAccess

async def require_current_session(db,actor):
    if actor is None:return  # The caller's existing actor/permission check governs missing actors.
    sid=getattr(actor,'business_session_id',None);pos=getattr(actor,'pos_session',None)
    version=getattr(actor,'authenticated_session_version',None)
    if version is None and pos is not None:version=pos.session_version
    if sid is not None and (getattr(actor,'actor_type',None)!='user' or getattr(actor,'user',None) is None):
        raise HTTPException(401,'Business session is no longer valid; sign in again')
    if sid is not None or pos is not None:
        if type(version) is not int or version<0:raise HTTPException(401,'Session epoch is invalid; sign in again')
    elif version is None:
        return  # Trusted legacy direct callers keep their existing entity checks.
    elif type(version) is not int or version<0:
        raise HTTPException(401,'Session epoch is invalid; sign in again')
    if getattr(actor,'actor_type',None)=='user':
        user=getattr(actor,'user',None)
        if user is None:raise HTTPException(401,'User context is no longer valid')
        query=select(User.id,User.role).where(User.id==user.id,User.company_id==actor.company_id,
            User.session_version==version,User.active.is_(True),User.deleted.is_(False))
        if sid is not None:
            query=query.join(BusinessSession,BusinessSession.user_id==User.id).where(
                BusinessSession.id==sid,BusinessSession.company_id==actor.company_id,
                BusinessSession.session_version==version,BusinessSession.audience=='backoffice',
                BusinessSession.revoked_at.is_(None),BusinessSession.expires_at>datetime.now(timezone.utc))
        valid=(await db.execute(query)).one_or_none()
        if valid is None:raise HTTPException(401,'Business credential is no longer valid; sign in again')
        if valid[1] not in {'owner','administrator'}:raise HTTPException(403,'Business user role is not authorized')
    elif getattr(actor,'actor_type',None)=='employee':
        employee=getattr(actor,'employee',None)
        if employee is None:raise HTTPException(401,'Employee context is no longer valid')
        query=select(Employee.id).where(Employee.id==employee.id,Employee.company_id==actor.company_id,
            Employee.session_version==version,Employee.active.is_(True),Employee.deleted.is_(False))
        if pos is not None:
            access=exists(select(EmployeeDeviceAccess.id).where(EmployeeDeviceAccess.employee_id==Employee.id,EmployeeDeviceAccess.device_id==PosSession.device_id))
            query=query.join(PosSession,PosSession.employee_id==Employee.id).join(Device,Device.id==PosSession.device_id).where(
                PosSession.id==pos.id,PosSession.token_hash==pos.token_hash,PosSession.company_id==actor.company_id,
                PosSession.session_version==version,PosSession.revoked_at.is_(None),PosSession.expires_at>datetime.now(timezone.utc),
                Device.company_id==actor.company_id,Device.active.is_(True),Device.deleted.is_(False),
                Device.removed_at.is_(None),Device.deactivated_at.is_(None),Device.branch_id==PosSession.branch_id,Device.shop_id==PosSession.shop_id,
                or_(Employee.device_restricted.is_(False),access))
        else:query=query.where(Employee.device_restricted.is_(False))
        if (await db.execute(query)).scalar_one_or_none() is None:
            raise HTTPException(401,'POS or employee credential is no longer valid; sign in again')

async def require_managed_business_session(db,actor):
    if getattr(actor,'business_session_id',None) is not None:await require_current_session(db,actor)
