"""One-use browser device invitations and fixed browser computation demo."""
import secrets
from datetime import timedelta, timezone
from hashlib import sha256
from typing import Annotated
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User, Project, Membership, Invitation, Device, BrowserTask, AgentEvent, utcnow
from ..security import current_user, passwords
from ..services import host, membership, device_output
from .agent import device_from_header

router=APIRouter(prefix='/api/v1',tags=['browser device demo'])
DB=Annotated[Session,Depends(get_db)]; Current=Annotated[User,Depends(current_user)]

class JoinBrowser(BaseModel):
    email:EmailStr
    device_name:str=Field(min_length=1,max_length=120)

class AssignBrowser(BaseModel):
    device_id:str

def invite(db,code):
    row=db.scalar(select(Invitation).where(Invitation.code_hash==sha256(code.encode()).hexdigest(),Invitation.kind=='BROWSER'))
    if not row or row.uses>=row.usage_limit or row.expires_at.replace(tzinfo=timezone.utc)<=utcnow(): raise HTTPException(404,'Invalid, expired, or used invite link')
    project=db.get(Project,row.project_id)
    if not project or project.status!='ACTIVE': raise HTTPException(404,'Invalid invite link')
    return row,project

def activity(db,project_id,device,event_type,metadata=None):
    db.add(AgentEvent(event_id=str(uuid4()),event_type=event_type,project_id=project_id,device_id=device.id,user_id=device.user_id,timestamp=utcnow(),metadata_json=metadata or {}))

def task_data(row):
    return {'id':row.id,'device_id':row.device_id,'project_id':row.project_id,'status':row.status,'processed_count':row.processed_count,'result_checksum':row.result_checksum,'created_at':row.created_at,'completed_at':row.completed_at}

EXPECTED_CHECKSUM=sum((number*number*31+7)%9973 for number in range(1,101))%1000000007

@router.post('/projects/{project_id}/browser-invites',status_code=201)
def create_invite(project_id:str,user:Current,db:DB):
    host(db,project_id,user.id)
    code=secrets.token_urlsafe(32)
    row=Invitation(code_hash=sha256(code.encode()).hexdigest(),project_id=project_id,creator_id=user.id,role='DEVELOPER',kind='BROWSER',expires_at=utcnow()+timedelta(hours=1),usage_limit=1)
    db.add(row);db.commit()
    return {'code':code,'expires_at':row.expires_at}

@router.get('/browser-invites/{code}')
def inspect(code:str,db:DB):
    _,project=invite(db,code)
    return {'project_name':project.name}

@router.post('/browser-invites/{code}/join',status_code=201)
async def join(code:str,body:JoinBrowser,db:DB):
    row,project=invite(db,code)
    email=str(body.email).lower()
    if db.scalar(select(User).where(User.email==email)): raise HTTPException(409,'Email already registered; use a different email for this one-time demo')
    user=User(email=email,password_hash=passwords.hash(secrets.token_urlsafe(48)))
    db.add(user);db.flush()
    db.add(Membership(project_id=project.id,user_id=user.id,role='DEVELOPER'))
    token=secrets.token_urlsafe(48)
    device=Device(user_id=user.id,project_id=project.id,device_name=body.device_name,operating_system='Browser',agent_version='browser-demo',credential_hash=sha256(token.encode()).hexdigest(),credential_expires_at=utcnow()+timedelta(days=1),connection_status='OFFLINE')
    db.add(device);db.flush();row.uses+=1
    activity(db,project.id,device,'browser.joined',{'device_name':body.device_name})
    try: db.commit()
    except IntegrityError:
        db.rollback();raise HTTPException(409,'Invite already used or device already registered')
    from .agent import hub
    await hub.broadcast(project.id,{'type':'demo.update','kind':'device','id':device.id})
    return {'project_id':project.id,'project_name':project.name,'device_id':device.id,'device_name':device.device_name,'email':email,'device_token':token}

@router.get('/projects/{project_id}/browser-demo')
def summary(project_id:str,user:Current,db:DB):
    member=membership(db,project_id,user.id)
    from .agent import hub
    devices=db.scalars(select(Device).where(Device.project_id==project_id,Device.deactivated_at.is_(None))).all()
    tasks=db.scalars(select(BrowserTask).where(BrowserTask.project_id==project_id).order_by(BrowserTask.created_at.desc()).limit(100)).all()
    events=db.scalars(select(AgentEvent).where(AgentEvent.project_id==project_id).order_by(AgentEvent.received_at.desc()).limit(50)).all()
    if member.role!='HOST':
        devices=[d for d in devices if d.user_id==user.id]
        ids={d.id for d in devices}
        tasks=[t for t in tasks if t.device_id in ids]
        events=[e for e in events if e.user_id==user.id]
    return {'devices':[{**device_output(d,db),'email':db.get(User,d.user_id).email,'kind':'BROWSER' if d.agent_version=='browser-demo' else 'AGENT'} for d in devices],
            'tasks':[task_data(t) for t in tasks],
            'activity':[{'id':e.event_id,'event_type':e.event_type,'device_id':e.device_id,'timestamp':e.timestamp,'metadata':e.metadata_json} for e in events]}

@router.post('/projects/{project_id}/browser-tasks',status_code=201)
async def assign(project_id:str,body:AssignBrowser,user:Current,db:DB):
    host(db,project_id,user.id)
    from .agent import hub
    device=db.get(Device,body.device_id)
    if not device or device.project_id!=project_id or device.agent_version!='browser-demo' or not hub.has_device(project_id,device.id): raise HTTPException(409,'Select a connected browser device')
    row=BrowserTask(project_id=project_id,device_id=device.id,created_by=user.id)
    db.add(row);db.flush();activity(db,project_id,device,'browser.task.assigned',{'task_id':row.id});db.commit()
    if not await hub.send_device(project_id,device.id,{'type':'browser.task','task_id':row.id,'count':100}):
        row.status='INTERRUPTED';db.commit()
    await hub.broadcast(project_id,{'type':'demo.update','kind':'task','id':row.id})
    return task_data(row)

@router.get('/browser-devices/me')
def guest_me(authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization)
    if device.agent_version!='browser-demo': raise HTTPException(403,'Browser device required')
    return {'device_id':device.id,'device_name':device.device_name,'email':db.get(User,device.user_id).email,'project_id':device.project_id,'project_name':db.get(Project,device.project_id).name}

def browser_frame(db:Session,device:Device,frame:dict):
    if device.agent_version!='browser-demo': raise ValueError('Browser device required')
    row=db.get(BrowserTask,frame.get('task_id'))
    if not row or row.device_id!=device.id or row.project_id!=device.project_id or row.status not in {'ASSIGNED','RUNNING'}: raise ValueError('Invalid browser task')
    if frame.get('type')=='browser.task.progress':
        count=frame.get('processed_count')
        if not isinstance(count,int) or count<row.processed_count or count>100: raise ValueError('Invalid progress')
        row.processed_count=count;row.status='RUNNING'
    elif frame.get('type')=='browser.task.result':
        if row.processed_count!=100 or frame.get('checksum')!=EXPECTED_CHECKSUM: raise ValueError('Incomplete or incorrect browser task')
        row.result_checksum=frame['checksum'];row.status='COMPLETED';row.completed_at=utcnow()
        activity(db,device.project_id,device,'browser.task.completed',{'task_id':row.id,'checksum':row.result_checksum})
    else: raise ValueError('Invalid browser frame')
    device.last_seen_at=utcnow();db.commit()
    return {'type':'demo.update','kind':'task','id':row.id}

def browser_disconnected(db:Session,device:Device):
    for row in db.scalars(select(BrowserTask).where(BrowserTask.device_id==device.id,BrowserTask.status.in_(['ASSIGNED','RUNNING']))).all(): row.status='INTERRUPTED'
    activity(db,device.project_id,device,'browser.disconnected');db.commit()
