from datetime import datetime, timezone
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User, Project, Membership, RevokedToken, Device, Invitation, utcnow
from ..schemas import Register, Login, UserOut, TokenOut, ProjectIn, ProjectPatch, ProjectOut, MemberIn, MemberOut, RoleIn, InviteIn, InviteOut, InviteInfo, InvitationOut, JoinIn, DeviceIn, DevicePatch, HeartbeatIn, DeviceOut
from ..security import passwords, issue_token, current_user, token_claims, auth_error
from .. import services

router = APIRouter(prefix='/api/v1')
DB = Annotated[Session, Depends(get_db)]
Current = Annotated[User, Depends(current_user)]
Claims = Annotated[dict, Depends(token_claims)]

@router.post('/auth/register', response_model=UserOut, status_code=201)
def register(body: Register, db: DB):
    user = User(email=body.email.lower(), password_hash=passwords.hash(body.password))
    db.add(user)
    try: db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Email already registered')
    db.refresh(user)
    return user

@router.post('/auth/login', response_model=TokenOut)
def login(body: Login, db: DB):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not passwords.verify(body.password, user.password_hash):
        raise HTTPException(401, 'Invalid credentials')
    return TokenOut(access_token=issue_token(user))

@router.get('/auth/me', response_model=UserOut)
def me(user: Current): return user

@router.post('/auth/logout', status_code=204)
def logout(claims: Claims, db: DB):
    db.add(RevokedToken(jti=claims['jti'], expires_at=datetime.fromtimestamp(claims['exp'], timezone.utc)))
    db.commit()

@router.post('/projects', response_model=ProjectOut, status_code=201)
def create_project(body: ProjectIn, user: Current, db: DB):
    project = Project(**body.model_dump(), owner_id=user.id)
    db.add(project)
    db.flush()
    db.add(Membership(project_id=project.id, user_id=user.id, role='HOST'))
    db.commit()
    db.refresh(project)
    return project

@router.get('/projects', response_model=list[ProjectOut])
def projects(user: Current, db: DB):
    return db.scalars(select(Project).join(Membership).where(Membership.user_id == user.id, Project.status == 'ACTIVE')).all()

@router.get('/projects/{project_id}', response_model=ProjectOut)
def project(project_id: str, user: Current, db: DB):
    services.membership(db, project_id, user.id)
    return db.get(Project, project_id)

@router.patch('/projects/{project_id}', response_model=ProjectOut)
def update_project(project_id: str, body: ProjectPatch, user: Current, db: DB):
    services.host(db, project_id, user.id)
    row = db.get(Project, project_id)
    for key, value in body.model_dump(exclude_unset=True).items(): setattr(row, key, value)
    row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return row

@router.delete('/projects/{project_id}', status_code=204)
def archive_project(project_id: str, user: Current, db: DB):
    services.host(db, project_id, user.id)
    row = db.get(Project, project_id)
    row.status = 'ARCHIVED'
    row.updated_at = utcnow()
    db.commit()

@router.get('/projects/{project_id}/members', response_model=list[MemberOut])
def members(project_id: str, user: Current, db: DB):
    member=services.membership(db, project_id, user.id)
    query=select(Membership, User).join(User).where(Membership.project_id == project_id)
    if member.role!='HOST':query=query.where(Membership.user_id==user.id)
    return [MemberOut(user_id=m.user_id, email=u.email, role=m.role) for m,u in db.execute(query).all()]

@router.post('/projects/{project_id}/members', response_model=MemberOut, status_code=201)
def add_member(project_id: str, body: MemberIn, user: Current, db: DB):
    services.host(db, project_id, user.id)
    target = db.scalar(select(User).where(User.email == body.email.lower()))
    if not target: raise HTTPException(404, 'User not found')
    row = Membership(project_id=project_id, user_id=target.id, role=body.role)
    db.add(row)
    try: db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Already a member')
    return MemberOut(user_id=target.id, email=target.email, role=row.role)

@router.patch('/projects/{project_id}/members/{member_id}', response_model=MemberOut)
def change_role(project_id: str, member_id: str, body: RoleIn, user: Current, db: DB):
    services.host(db, project_id, user.id)
    row = db.scalar(select(Membership).where(Membership.project_id == project_id, Membership.user_id == member_id))
    if not row: raise HTTPException(404, 'Member not found')
    if row.role == 'HOST' and body.role != 'HOST' and services.count_hosts(db, project_id) <= 1:
        raise HTTPException(409, 'Cannot remove the only host')
    row.role = body.role
    db.commit()
    return MemberOut(user_id=row.user_id, email=db.get(User, row.user_id).email, role=row.role)

@router.delete('/projects/{project_id}/members/{member_id}', status_code=204)
def remove_member(project_id: str, member_id: str, user: Current, db: DB):
    services.host(db, project_id, user.id)
    row = db.scalar(select(Membership).where(Membership.project_id == project_id, Membership.user_id == member_id))
    if not row: raise HTTPException(404, 'Member not found')
    if row.role == 'HOST' and services.count_hosts(db, project_id) <= 1:
        raise HTTPException(409, 'Cannot remove the only host')
    for device in db.scalars(select(Device).where(Device.project_id==project_id,Device.user_id==member_id)).all():
        device.deactivated_at=utcnow();device.credential_hash=None;device.credential_expires_at=None;device.connection_status='OFFLINE'
    db.delete(row)
    db.commit()

@router.post('/projects/{project_id}/invitations', response_model=InviteOut, status_code=201)
def invite(project_id: str, body: InviteIn, user: Current, db: DB):
    services.host(db, project_id, user.id)
    row, code = services.new_invitation(db, project_id, user.id, body.role, body.expires_in_hours, body.usage_limit)
    return InviteOut(id=row.id, code=code, expires_at=row.expires_at)

@router.get('/projects/{project_id}/invitations', response_model=list[InvitationOut])
def invitations(project_id: str, user: Current, db: DB):
    services.host(db, project_id, user.id)
    rows=db.scalars(select(Invitation).where(Invitation.project_id==project_id,Invitation.kind=='MEMBER').order_by(Invitation.created_at.desc())).all()
    now=utcnow()
    return [InvitationOut(id=r.id,project_id=r.project_id,role=r.role,expires_at=r.expires_at,usage_limit=r.usage_limit,uses=r.uses,created_at=r.created_at,status='REVOKED' if r.revoked_at else 'EXPIRED' if r.expires_at.replace(tzinfo=timezone.utc)<=now else 'USED' if r.uses>=r.usage_limit else 'ACTIVE') for r in rows]

@router.delete('/projects/{project_id}/invitations/{invitation_id}',status_code=204)
def revoke_invitation(project_id:str,invitation_id:str,user:Current,db:DB):
    services.host(db,project_id,user.id)
    row=db.scalar(select(Invitation).where(Invitation.id==invitation_id,Invitation.project_id==project_id,Invitation.kind=='MEMBER'))
    if not row: raise HTTPException(404,'Invitation not found')
    if not row.revoked_at: row.revoked_at=utcnow();db.commit()

@router.get('/invitations/{code}', response_model=InviteInfo)
def inspect_invite(code: str, request: Request, db: DB):
    row = services.invitation(db, code)
    if row.kind != 'MEMBER': raise HTTPException(404, 'Invalid invitation')
    creator = db.get(User, row.creator_id)
    return InviteInfo(project_id=row.project_id, project_name=db.get(Project, row.project_id).name,
        role=row.role, expires_at=row.expires_at, host_name=creator.email.split('@')[0],
        coordinator_url=str(request.base_url).rstrip('/'))

@router.post('/invitations/join', response_model=ProjectOut)
def join(body: JoinIn, user: Current, db: DB):
    row = services.invitation(db, body.code)
    if row.kind != 'MEMBER': raise HTTPException(404, 'Invalid invitation')
    if db.scalar(select(Membership).where(Membership.project_id == row.project_id, Membership.user_id == user.id)):
        raise HTTPException(409, 'Already a member')
    used=db.execute(update(Invitation).where(Invitation.id==row.id,Invitation.uses<Invitation.usage_limit,Invitation.revoked_at.is_(None),Invitation.expires_at>utcnow()).values(uses=Invitation.uses+1).execution_options(synchronize_session=False))
    if used.rowcount!=1:
        db.rollback();raise HTTPException(409,'Invitation is no longer available')
    db.add(Membership(project_id=row.project_id, user_id=user.id, role=row.role))
    try:db.commit()
    except IntegrityError:
        db.rollback();raise HTTPException(409,'Already a member or invitation unavailable')
    return db.get(Project, row.project_id)

@router.post('/devices/register', response_model=DeviceOut, status_code=201)
def register_device(body: DeviceIn, user: Current, db: DB):
    services.membership(db, body.project_id, user.id)
    row = Device(**body.model_dump(), user_id=user.id)
    db.add(row)
    try: db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Device already registered')
    db.refresh(row)
    return services.device_output(row,db)

@router.get('/devices', response_model=list[DeviceOut])
def devices(user: Current, db: DB, project_id: str | None = None):
    from sqlalchemy import or_
    statement = select(Device).join(Membership, Membership.project_id == Device.project_id).where(Membership.user_id == user.id,or_(Membership.role=='HOST',Device.user_id==user.id))
    if project_id:
        services.membership(db, project_id, user.id)
        statement = statement.where(Device.project_id == project_id)
    return [services.device_output(row,db) for row in db.scalars(statement).all()]

@router.post('/devices/heartbeat', response_model=DeviceOut)
def heartbeat(body: HeartbeatIn, user: Current, db: DB):
    row = db.get(Device, body.device_id)
    if not row or row.user_id != user.id: raise HTTPException(404, 'Device not found')
    services.membership(db, row.project_id, user.id)
    row.last_seen_at = utcnow()
    db.commit()
    return services.device_output(row,db)

@router.patch('/devices/{device_id}', response_model=DeviceOut)
def update_device(device_id: str, body: DevicePatch, user: Current, db: DB):
    row = db.get(Device, device_id)
    if not row or row.user_id != user.id: raise HTTPException(404, 'Device not found')
    services.membership(db,row.project_id,user.id)
    for key, value in body.model_dump(exclude_unset=True).items(): setattr(row, key, value)
    db.commit()
    return services.device_output(row,db)
