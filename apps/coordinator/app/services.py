from datetime import datetime, timedelta, timezone
from hashlib import sha256
import secrets
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import User, Project, Membership, Invitation, Device, utcnow

def membership(db: Session, project_id: str, user_id: str) -> Membership:
    member = db.scalar(select(Membership).where(Membership.project_id == project_id, Membership.user_id == user_id))
    project = db.get(Project, project_id)
    if not member or not project or project.status != 'ACTIVE':
        raise HTTPException(404, 'Project not found')
    return member

def host(db: Session, project_id: str, user_id: str) -> Membership:
    member = membership(db, project_id, user_id)
    if member.role != 'HOST':
        raise HTTPException(403, 'Host role required')
    return member

def count_hosts(db: Session, project_id: str) -> int:
    return len(db.scalars(select(Membership).where(Membership.project_id == project_id, Membership.role == 'HOST')).all())

def invitation(db: Session, code: str) -> Invitation:
    value = db.scalar(select(Invitation).where(Invitation.code_hash == sha256(code.encode()).hexdigest()))
    if not value or value.revoked_at or value.expires_at.replace(tzinfo=timezone.utc) <= utcnow() or value.uses >= value.usage_limit:
        raise HTTPException(404, 'Invalid or expired invitation')
    project = db.get(Project, value.project_id)
    if not project or project.status != 'ACTIVE':
        raise HTTPException(404, 'Invalid or expired invitation')
    return value

def new_invitation(db: Session, project_id: str, creator_id: str, role: str, hours: int, limit: int) -> tuple[Invitation, str]:
    code = secrets.token_urlsafe(32)
    row = Invitation(code_hash=sha256(code.encode()).hexdigest(), project_id=project_id, creator_id=creator_id, role=role, expires_at=utcnow() + timedelta(hours=hours), usage_limit=limit)
    db.add(row)
    db.commit()
    return row, code

def device_output(device: Device) -> dict:
    seen = device.last_seen_at.replace(tzinfo=timezone.utc)
    # The database flag alone survives a coordinator crash. The live socket is
    # authoritative for presence in the supported single-worker deployment.
    from .api.agent import hub
    from .api.agent import credential_active
    connected = credential_active(device) and hub.has_device(device.project_id, device.id, device.credential_hash) and utcnow() - seen <= timedelta(minutes=2)
    unavailable = bool(device.deactivated_at or (device.credential_expires_at and device.credential_expires_at.replace(tzinfo=timezone.utc) <= utcnow()))
    return {**{key: getattr(device, key) for key in ('id','user_id','project_id','device_name','operating_system','agent_version','last_seen_at','registered_at')}, 'connection_status': 'UNAVAILABLE' if unavailable else 'CONNECTED' if connected else 'OFFLINE'}
