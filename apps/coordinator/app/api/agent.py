import hashlib
import base64
import json
import logging
import secrets
import asyncio
from datetime import datetime, timedelta
from datetime import timezone
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, Header, Response
from pydantic import BaseModel, Field
from pydantic import ValidationError
from sqlalchemy import select, or_, update
from sqlalchemy.orm import Session
import jwt
from ..database import get_db, SessionLocal
from ..models import User, Device, AgentEnrollmentCode, AgentWorkspace, AgentEvent, Membership, Project, RevokedToken, GitReport, Task, TaskActivity, ValidationResult, TaskArtifact, utcnow
from ..security import current_user, secret
from .. import services
from ..agent_schemas import EventEnvelope, EventOut, DeviceCredential, WorkspaceOut, AgentEnrollmentCreateOut, AgentEnrollmentRedeemIn, AgentEnrollmentRedeemOut
from ..task_schemas import GitReportIn, GitReportOut

router = APIRouter(prefix='/api/v1')
DB = Annotated[Session, Depends(get_db)]
Current = Annotated[User, Depends(current_user)]
log = logging.getLogger('meshmind.agent')

class TaskRejectIn(BaseModel):
    reason:str=Field(min_length=1,max_length=500)

class TaskProgressIn(BaseModel):
    completed_units:int=Field(ge=0)
    total_units:int=Field(gt=0)
    detail:str=Field(default='',max_length=500)

class TaskFailureIn(BaseModel):
    reason:str=Field(min_length=1,max_length=2000)

class TaskSubmissionIn(BaseModel):
    evidence:dict=Field(default_factory=dict)

class AgentArtifactIn(BaseModel):
    file_name:str=Field(min_length=1,max_length=200,pattern=r'^[A-Za-z0-9][A-Za-z0-9._ -]*$')
    sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    content_base64:str=Field(min_length=4,max_length=7_000_000)

def artifact_metadata(row:TaskArtifact):
    return {k:getattr(row,k) for k in ('id','task_id','project_id','device_id','uploaded_by','direction','file_name','sha256','size_bytes','created_at')}

def credential_active(device: Device) -> bool:
    return bool(device.credential_hash and not device.deactivated_at and (device.credential_expires_at is None or device.credential_expires_at.replace(tzinfo=timezone.utc) > utcnow()))

class Hub:
    def __init__(self): self.clients: dict[str,dict[WebSocket,tuple[str,str,str|None,int|None]]] = {}; self.credentials: dict[WebSocket,str] = {}; self.member_jtis: dict[WebSocket,str] = {}
    def add(self, project: str, ws: WebSocket, identity: tuple[str,str,str|None,int|None]): self.clients.setdefault(project,{})[ws] = identity
    def remove(self, project: str, ws: WebSocket): self.clients.get(project,{}).pop(ws,None); self.credentials.pop(ws,None); self.member_jtis.pop(ws,None)
    def has_device(self,project:str,device_id:str,credential_hash:str|None=None)->bool:
        return any(identity[0]=='device' and identity[2]==device_id and (credential_hash is None or self.credentials.get(ws)==credential_hash) for ws,identity in self.clients.get(project,{}).items())
    async def send_device(self,project:str,device_id:str,payload:dict)->bool:
        with SessionLocal() as db:
            device=db.get(Device,device_id)
            if not device or not credential_active(device) or not self.has_device(project,device_id,device.credential_hash): return False
        for ws,identity in list(self.clients.get(project,{}).items()):
            if identity[0]=='device' and identity[2]==device_id and self.credentials.get(ws)==device.credential_hash:
                try: await ws.send_json(payload);return True
                except Exception: self.remove(project,ws)
        return False
    async def broadcast(self, project: str, payload: dict):
        for ws,identity in list(self.clients.get(project,{}).items()):
            kind,user_id,device_id,expiry = identity
            with SessionLocal() as db:
                member=db.scalar(select(Membership).where(Membership.project_id == project,Membership.user_id == user_id))
                authorized = bool(member)
                if kind == 'member' and expiry is not None:
                    authorized = authorized and datetime.now(timezone.utc).timestamp() < expiry
                    if ws in self.member_jtis:authorized=authorized and not db.get(RevokedToken,self.member_jtis[ws])
                if kind == 'device':
                    device = db.get(Device,device_id)
                    authorized = authorized and bool(device and credential_active(device) and device.credential_hash == self.credentials.get(ws))
            if not authorized:
                self.remove(project,ws)
                try: await ws.close(code=1008)
                except Exception: pass
                continue
            # Members receive only a refresh signal. Resource reads independently
            # enforce ownership; project-wide event metadata never leaves here.
            outgoing=payload if member and member.role=='HOST' else {'type':'workspace.updated'}
            if kind=='device':
                # Keep the established worker notification protocol, but never
                # relay another member's file/workspace event metadata.
                if payload.get('type')!='event' or payload.get('event',{}).get('user_id')==user_id:
                    outgoing=payload
            try: await ws.send_json(outgoing)
            except Exception: self.remove(project,ws)
hub = Hub()

def token_hash(token: str) -> str: return hashlib.sha256(token.encode()).hexdigest()

def device_from_header(db: Session, authorization: str | None) -> Device:
    if not authorization or not authorization.startswith('Bearer '): raise HTTPException(401,'Agent credential required')
    row=db.scalar(select(Device).where(Device.credential_hash == token_hash(authorization[7:]),Device.deactivated_at.is_(None)))
    if not row or not credential_active(row): raise HTTPException(401,'Invalid or expired agent credential')
    services.membership(db,row.project_id,row.user_id)
    return row

@router.get('/agents/project')
def agent_project(authorization: Annotated[str | None, Header()] = None, db: Session = Depends(get_db)):
    row=device_from_header(db,authorization)
    project=db.get(Project,row.project_id)
    return {'id':project.id,'repository_url':project.repository_url,'default_branch':project.default_branch,'device_id':row.id,'user_id':row.user_id}

@router.post('/agents/git-report', response_model=GitReportOut, status_code=201)
def agent_git_report(body: GitReportIn, authorization: Annotated[str | None, Header()] = None, db: Session = Depends(get_db)):
    device=device_from_header(db,authorization)
    if body.device_id != device.id: raise HTTPException(403,'Device mismatch')
    data=body.model_dump(mode='json');data['collected_at']=body.collected_at
    report=GitReport(project_id=device.project_id,user_id=device.user_id,**data)
    db.add(report);db.commit();db.refresh(report)
    return report

@router.get('/agents/tasks')
def agent_tasks(authorization: Annotated[str | None, Header()] = None, db: Session = Depends(get_db)):
    device=device_from_header(db,authorization)
    assigned=db.scalars(select(Task).where(Task.project_id==device.project_id,Task.assigned_user_id==device.user_id,or_(Task.assigned_device_id.is_(None),Task.assigned_device_id==device.id))).all()
    expired=[r for r in assigned if r.status=='PENDING_ACCEPTANCE' and r.lease_expires_at and r.lease_expires_at.replace(tzinfo=timezone.utc)<=utcnow()]
    from .. import task_service as ts
    for task in expired:
        ts.transition(db,task,device.user_id,'READY')
        task.assigned_user_id=None;task.assigned_device_id=None;task.lease_expires_at=None;task.accepted_at=None;task.progress=None
        task.updated_at=utcnow()
        db.add(TaskActivity(task_id=task.id,actor_id=device.user_id,action='ASSIGNMENT_EXPIRED',details={'device_id':device.id}))
    if expired:db.commit()
    rows=[r for r in assigned if r not in expired and r.status in {'PENDING_ACCEPTANCE','ACCEPTED','IN_PROGRESS','SUBMITTED_FOR_REVIEW'}]
    return [{'id':r.id,'title':r.title,'description':r.description,'status':r.status,'branch_name':r.branch_name,'allowed_files':r.allowed_files,'restricted_files':r.restricted_files,'target_module':r.target_module,'testing_requirements':r.testing_requirements,'progress':r.progress,'lease_expires_at':r.lease_expires_at} for r in rows]

def assigned_task(db:Session,device:Device,task_id:str)->Task:
    task=db.get(Task,task_id)
    if not task or task.project_id!=device.project_id or task.assigned_user_id!=device.user_id or task.assigned_device_id not in (None,device.id):
        raise HTTPException(404,'Task assignment not found')
    if task.status=='PENDING_ACCEPTANCE' and task.lease_expires_at and task.lease_expires_at.replace(tzinfo=timezone.utc)<=utcnow():
        from .. import task_service as ts
        ts.transition(db,task,device.user_id,'READY')
        task.assigned_user_id=None;task.assigned_device_id=None;task.lease_expires_at=None;task.accepted_at=None;task.progress=None
        task.updated_at=utcnow()
        db.add(TaskActivity(task_id=task.id,actor_id=device.user_id,action='ASSIGNMENT_EXPIRED',details={'device_id':device.id}));db.commit()
        raise HTTPException(409,'Assignment expired; ask the host to reassign the task')
    return task

async def task_action(db:Session,task:Task,device:Device,action:str,details:dict,status:str|None=None):
    previous=task.status
    if status:
        from .. import task_service as ts
        ts.transition(db,task,device.user_id,status)
    if action=='PROGRESS':
        task.progress=min(99,int(details['completed_units']*100/details['total_units']))
    if action=='FAILED':task.failure_reason=details['reason'][:2000]
    db.add(TaskActivity(task_id=task.id,actor_id=device.user_id,action=action,details=details))
    task.updated_at=utcnow();db.commit();db.refresh(task)
    await hub.broadcast(task.project_id,{'type':'task.updated','task_id':task.id,'status':task.status})
    return {'id':task.id,'status':task.status,'progress':task.progress,'failure_reason':task.failure_reason}

@router.post('/agents/tasks/{task_id}/accept')
async def accept_task(task_id:str,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization);task=assigned_task(db,device,task_id)
    if task.status!='PENDING_ACCEPTANCE':raise HTTPException(409,'Task is no longer awaiting acceptance')
    return await task_action(db,task,device,'ACCEPTED',{},'ACCEPTED')

@router.post('/agents/tasks/{task_id}/reject')
async def reject_task(task_id:str,body:TaskRejectIn,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization);task=assigned_task(db,device,task_id)
    if task.status!='PENDING_ACCEPTANCE':raise HTTPException(409,'Only a pending assignment can be rejected')
    return await task_action(db,task,device,'REJECTED',{'reason':body.reason},'REJECTED')

@router.post('/agents/tasks/{task_id}/start')
async def start_task(task_id:str,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization);task=assigned_task(db,device,task_id)
    if task.status!='ACCEPTED':raise HTTPException(409,'Accept the assignment before starting it')
    return await task_action(db,task,device,'STARTED',{},'IN_PROGRESS')

@router.post('/agents/tasks/{task_id}/progress')
async def progress_task(task_id:str,body:TaskProgressIn,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization);task=assigned_task(db,device,task_id)
    if task.status!='IN_PROGRESS':raise HTTPException(409,'Task must be in progress')
    if body.completed_units>body.total_units:raise HTTPException(422,'Completed units exceed total')
    if task.progress is not None and int(body.completed_units*100/body.total_units)<task.progress:raise HTTPException(409,'Progress cannot move backwards')
    return await task_action(db,task,device,'PROGRESS',body.model_dump())

@router.post('/agents/tasks/{task_id}/fail')
async def fail_task(task_id:str,body:TaskFailureIn,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization);task=assigned_task(db,device,task_id)
    if task.status not in {'ACCEPTED','IN_PROGRESS'}:raise HTTPException(409,'Only accepted or running tasks can be failed')
    return await task_action(db,task,device,'FAILED',{'reason':body.reason},'FAILED')

@router.post('/agents/tasks/{task_id}/submit')
async def submit_task(task_id:str,body:TaskSubmissionIn,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization);task=assigned_task(db,device,task_id)
    if task.status!='IN_PROGRESS':raise HTTPException(409,'Only an in-progress task can be submitted')
    result_id=body.evidence.get('validation_result_id')
    result=db.get(ValidationResult,result_id) if isinstance(result_id,str) else None
    if not result or result.task_id!=task.id or result.device_id!=device.id or result.project_id!=device.project_id or result.status!='PASSED':
        raise HTTPException(422,'Submission requires a persisted PASSED validation result for this task and device')
    return await task_action(db,task,device,'SUBMITTED_FOR_REVIEW',{'evidence':body.evidence},'SUBMITTED_FOR_REVIEW')

@router.get('/agents/tasks/{task_id}/artifacts')
def assigned_artifacts(task_id:str,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization);assigned_task(db,device,task_id)
    return [artifact_metadata(r) for r in db.scalars(select(TaskArtifact).where(TaskArtifact.task_id==task_id,TaskArtifact.direction=='INPUT')).all()]

@router.get('/agents/tasks/{task_id}/artifacts/{artifact_id}')
def assigned_artifact(task_id:str,artifact_id:str,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization);assigned_task(db,device,task_id)
    row=db.scalar(select(TaskArtifact).where(TaskArtifact.id==artifact_id,TaskArtifact.task_id==task_id,TaskArtifact.direction=='INPUT'))
    if not row:raise HTTPException(404,'Input artifact not found')
    return {**artifact_metadata(row),'content_base64':base64.b64encode(row.content).decode('ascii')}

@router.post('/agents/tasks/{task_id}/artifacts',status_code=201)
def upload_agent_artifact(task_id:str,body:AgentArtifactIn,response:Response,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization);task=assigned_task(db,device,task_id)
    if task.status!='IN_PROGRESS':raise HTTPException(409,'Task must be running before outputs can be uploaded')
    try:data=base64.b64decode(body.content_base64,validate=True)
    except (ValueError,base64.binascii.Error):raise HTTPException(422,'Invalid base64 output')
    if not data or len(data)>5*1024*1024:raise HTTPException(413,'Output must be between 1 byte and 5 MiB')
    if hashlib.sha256(data).hexdigest()!=body.sha256:raise HTTPException(422,'Output checksum mismatch')
    existing=db.scalar(select(TaskArtifact).where(TaskArtifact.task_id==task.id,TaskArtifact.sha256==body.sha256,TaskArtifact.direction=='OUTPUT'))
    if existing:response.status_code=200;return artifact_metadata(existing)
    row=TaskArtifact(task_id=task.id,project_id=task.project_id,device_id=device.id,uploaded_by=device.user_id,direction='OUTPUT',file_name=body.file_name,sha256=body.sha256,size_bytes=len(data),content=data)
    db.add(row);db.commit();db.refresh(row);db.add(TaskActivity(task_id=task.id,actor_id=device.user_id,action='OUTPUT_UPLOADED',details={'artifact_id':row.id,'sha256':row.sha256,'size_bytes':row.size_bytes}));db.commit()
    return artifact_metadata(row)

@router.post('/devices/{device_id}/enroll', response_model=DeviceCredential)
def enroll(device_id: str, user: Current, db: DB):
    row = db.get(Device,device_id)
    if not row or row.user_id != user.id: raise HTTPException(404,'Device not found')
    services.membership(db,row.project_id,user.id)
    token = secrets.token_urlsafe(48)
    row.credential_hash = token_hash(token)
    row.credential_expires_at = utcnow() + timedelta(days=30)
    row.deactivated_at = None
    row.connection_status = 'OFFLINE'
    db.commit()
    return DeviceCredential(device_id=row.id,device_token=token)

@router.post('/projects/{project_id}/agent-enrollment-codes',response_model=AgentEnrollmentCreateOut,status_code=201)
def create_agent_enrollment_code(project_id:str,user:Current,db:DB):
    services.membership(db,project_id,user.id)
    now=utcnow();code=secrets.token_urlsafe(32);expires=now+timedelta(minutes=15)
    db.execute(update(AgentEnrollmentCode).where(AgentEnrollmentCode.project_id==project_id,
        AgentEnrollmentCode.user_id==user.id,AgentEnrollmentCode.consumed_at.is_(None),
        AgentEnrollmentCode.revoked_at.is_(None)).values(revoked_at=now))
    row=AgentEnrollmentCode(code_hash=token_hash(code),project_id=project_id,user_id=user.id,expires_at=expires)
    db.add(row);db.commit()
    return AgentEnrollmentCreateOut(code=code,expires_at=expires)

@router.post('/agents/enrollment/redeem',response_model=AgentEnrollmentRedeemOut)
def redeem_agent_enrollment(body:AgentEnrollmentRedeemIn,db:DB):
    code_hash=token_hash(body.code);now=utcnow()
    row=db.scalar(select(AgentEnrollmentCode).where(AgentEnrollmentCode.code_hash==code_hash))
    if not row or row.consumed_at or row.revoked_at or row.expires_at.replace(tzinfo=timezone.utc)<=now:
        raise HTTPException(401,'Agent setup code is invalid, expired, revoked, or already used')
    if not db.scalar(select(Membership).where(Membership.project_id==row.project_id,Membership.user_id==row.user_id)):
        raise HTTPException(403,'Project membership is no longer active')
    claimed=db.execute(update(AgentEnrollmentCode).where(AgentEnrollmentCode.id==row.id,
        AgentEnrollmentCode.consumed_at.is_(None),AgentEnrollmentCode.revoked_at.is_(None),
        AgentEnrollmentCode.expires_at>now).values(consumed_at=now).execution_options(synchronize_session=False))
    if claimed.rowcount!=1:raise HTTPException(401,'Agent setup code is invalid, expired, revoked, or already used')
    device=db.scalar(select(Device).where(Device.user_id==row.user_id,Device.project_id==row.project_id,Device.device_name==body.device_name))
    if device and hub.has_device(row.project_id,device.id):
        db.rollback();raise HTTPException(409,'A device with this name is already connected; choose another device name')
    if device is None:
        device=Device(user_id=row.user_id,project_id=row.project_id,device_name=body.device_name,
            operating_system=body.operating_system,agent_version=body.agent_version)
        db.add(device);db.flush()
    else:
        device.operating_system=body.operating_system;device.agent_version=body.agent_version
    token=secrets.token_urlsafe(48);device.credential_hash=token_hash(token)
    device.credential_expires_at=now+timedelta(days=30);device.deactivated_at=None
    device.connection_status='OFFLINE';device.last_seen_at=now
    db.commit()
    return AgentEnrollmentRedeemOut(device_id=device.id,user_id=row.user_id,device_token=token)

@router.post('/devices/{device_id}/deactivate', status_code=204)
def deactivate(device_id: str, user: Current, db: DB):
    row = db.get(Device,device_id)
    if not row: raise HTTPException(404,'Device not found')
    member = services.membership(db,row.project_id,user.id)
    if row.user_id != user.id and member.role != 'HOST': raise HTTPException(403,'Not permitted')
    row.deactivated_at = utcnow(); row.credential_hash = None; row.credential_expires_at = None; row.connection_status = 'OFFLINE'
    db.commit()

@router.get('/projects/{project_id}/workspaces', response_model=list[WorkspaceOut])
def workspaces(project_id: str, user: Current, db: DB):
    member=services.membership(db,project_id,user.id)
    query=select(AgentWorkspace).where(AgentWorkspace.project_id == project_id)
    if member.role!='HOST':query=query.join(Device,Device.id==AgentWorkspace.device_id).where(Device.user_id==user.id)
    return db.scalars(query).all()

@router.get('/projects/{project_id}/events', response_model=list[EventOut])
def events(project_id: str, user: Current, db: DB, limit: int = 100):
    member=services.membership(db,project_id,user.id)
    query=select(AgentEvent).where(AgentEvent.project_id == project_id)
    if member.role!='HOST':query=query.where(AgentEvent.user_id==user.id)
    rows = db.scalars(query.order_by(AgentEvent.received_at.desc()).limit(min(max(limit,1),200))).all()
    return [EventOut(event_id=r.event_id,event_type=r.event_type,project_id=r.project_id,device_id=r.device_id,user_id=r.user_id,timestamp=r.timestamp.replace(tzinfo=timezone.utc),metadata=r.metadata_json) for r in rows]

def authenticate(db: Session, token: str, project_id: str):
    device = db.scalar(select(Device).where(Device.credential_hash == token_hash(token),Device.project_id == project_id,Device.deactivated_at.is_(None)))
    if device and credential_active(device):
        services.membership(db,project_id,device.user_id)
        return ('device',device.user_id,device.id,None)
    try: claims = jwt.decode(token,secret(),algorithms=['HS256'],options={'require':['sub','jti','exp']})
    except jwt.PyJWTError: return None
    if db.get(RevokedToken,claims['jti']) or not db.get(User,claims['sub']): return None
    try: services.membership(db,project_id,claims['sub'])
    except HTTPException: return None
    return ('member',claims['sub'],None,claims['exp'])

def ingest(db: Session, event: EventEnvelope, device: Device) -> bool:
    if str(event.project_id) != device.project_id or str(event.device_id) != device.id or str(event.user_id) != device.user_id:
        raise ValueError('Event identity mismatch')
    services.membership(db,device.project_id,device.user_id)
    if event.event_type not in {'agent.connected','agent.disconnected','device.heartbeat','file.changed','git.branch.updated','git.commit','workspace.status'}:
        raise ValueError('Device may not emit this event type')
    if db.get(AgentEvent,str(event.event_id)): return False
    if event.event_type == 'workspace.status':
        workspace_id = event.metadata.get('workspace_id')
        url = event.metadata.get('repository_url')
        if not isinstance(workspace_id,str) or not isinstance(url,str) or url != db.get(Project,device.project_id).repository_url:
            raise ValueError('Workspace does not match approved repository')
        row = db.scalar(select(AgentWorkspace).where(AgentWorkspace.device_id == device.id,AgentWorkspace.workspace_id == workspace_id))
        if row is None:
            row = AgentWorkspace(device_id=device.id,project_id=device.project_id,workspace_id=workspace_id,repository_url=url)
            db.add(row)
        row.branch = str(event.metadata.get('branch') or '')[:200]
        row.status = str(event.metadata.get('status') or 'UNKNOWN')[:20]
        row.last_reported_at = utcnow()
    if event.event_type in {'file.changed','git.branch.updated','git.commit'}:
        workspace_id = event.metadata.get('workspace_id')
        if not db.scalar(select(AgentWorkspace).where(AgentWorkspace.device_id == device.id,AgentWorkspace.workspace_id == workspace_id)):
            raise ValueError('Unregistered workspace')
    if event.event_type == 'file.changed' and not event.metadata.get('related_task_id'):
        path=event.metadata.get('path');branch=event.metadata.get('branch')
        tasks=db.scalars(select(Task).where(Task.project_id == device.project_id,Task.assigned_user_id == device.user_id,or_(Task.assigned_device_id.is_(None),Task.assigned_device_id == device.id),Task.status != 'COMPLETED')).all()
        matches=[task for task in tasks if (task.branch_name and task.branch_name == branch) or path in (task.allowed_files or [])]
        if len(matches)==1: event.metadata['related_task_id']=matches[0].id
    if event.event_type == 'file.changed' and event.metadata.get('related_task_id'):
        task=db.get(Task,event.metadata['related_task_id'])
        if not task or task.project_id != device.project_id or task.assigned_user_id != device.user_id:
            raise ValueError('Invalid related task')
    db.add(AgentEvent(event_id=str(event.event_id),event_type=event.event_type,project_id=device.project_id,device_id=device.id,user_id=device.user_id,timestamp=event.timestamp,metadata_json=event.metadata))
    device.last_seen_at = utcnow()
    db.commit()
    return True

@router.websocket('/projects/{project_id}/stream')
async def stream(ws: WebSocket, project_id: str):
    await ws.accept()
    kind = user_id = device_id = credential_hash = expiry = None
    try:
        frame = await asyncio.wait_for(ws.receive_json(),timeout=10)
        if not isinstance(frame,dict) or frame.get('type') != 'auth' or not isinstance(frame.get('token'),str):
            await ws.close(code=1008); return
        with SessionLocal() as db: auth = authenticate(db,frame['token'],project_id)
        if not auth:
            await ws.close(code=1008); return
        kind,user_id,device_id,expiry = auth
        hub.add(project_id,ws,auth)
        if kind=='member':hub.member_jtis[ws]=jwt.decode(frame['token'],secret(),algorithms=['HS256'])['jti']
        if kind == 'device':
            with SessionLocal() as db:
                device=db.get(Device,device_id)
                credential_hash=device.credential_hash
                hub.credentials[ws]=credential_hash
                device.connection_status='CONNECTED'; device.last_seen_at=utcnow(); db.commit()
                if device.agent_version=='browser-demo':
                    from .browser_demo import activity
                    activity(db,project_id,device,'browser.connected');db.commit()
        await ws.send_json({'type':'ready','project_id':project_id,'device_id':device_id})
        if kind=='device': await hub.broadcast(project_id,{'type':'demo.update','kind':'device','id':device_id})
        while True:
            frame = await asyncio.wait_for(ws.receive_json(),timeout=75 if kind=='device' else None)
            if kind == 'member':
                with SessionLocal() as db:
                    if (expiry is not None and datetime.now(timezone.utc).timestamp() >= expiry) or not db.scalar(select(Membership).where(Membership.project_id == project_id,Membership.user_id == user_id)):
                        await ws.close(code=1008); return
                continue
            with SessionLocal() as db:
                device=db.get(Device,device_id)
                if not device or not credential_active(device) or device.credential_hash != credential_hash or not db.scalar(select(Membership).where(Membership.project_id == project_id,Membership.user_id == user_id)):
                    await ws.close(code=1008); return
                if isinstance(frame,dict) and frame.get('type')=='heartbeat':
                    device.last_seen_at=utcnow();db.commit()
                    await ws.send_json({'type':'heartbeat.ack'})
                    continue
                if not isinstance(frame,dict) or frame.get('type') != 'event':
                    if isinstance(frame,dict) and frame.get('type') in {'browser.task.progress','browser.task.result'}:
                        from .browser_demo import browser_frame
                        try: update=browser_frame(db,device,frame)
                        except (ValueError,TypeError):
                            db.rollback();await ws.send_json({'type':'error','message':'Invalid browser task reply'});continue
                        await hub.broadcast(project_id,update)
                        continue
                    if isinstance(frame,dict) and frame.get('type') in {'demo.message.reply','demo.batch.started','demo.batch.progress','demo.batch.result'}:
                        from .network_lab import receive_reply
                        try: update=receive_reply(db,device,frame)
                        except (ValueError,TypeError):
                            db.rollback();await ws.send_json({'type':'error','message':'Invalid demo reply'});continue
                        await hub.broadcast(project_id,update)
                        continue
                    await ws.send_json({'type':'error','message':'Expected event'}); continue
                try:
                    event=EventEnvelope.model_validate(frame.get('event'))
                    inserted=ingest(db,event,device)
                except (ValidationError,ValueError) as exc:
                    db.rollback()
                    await ws.send_json({'type':'error','message':'Invalid event'}); continue
                await ws.send_json({'type':'ack','event_id':str(event.event_id),'duplicate':not inserted})
                if inserted:
                    await hub.broadcast(project_id,{'type':'event','event':event.model_dump(mode='json')})
    except WebSocketDisconnect:
        pass
    except asyncio.TimeoutError:
        await ws.close(code=1001)
    except Exception:
        log.exception('Agent stream error')
    finally:
        hub.remove(project_id,ws)
        if kind == 'device' and device_id:
            with SessionLocal() as db:
                device=db.get(Device,device_id)
                if device and not any(info[2] == device_id for info in hub.clients.get(project_id,{}).values()):
                    device.connection_status='OFFLINE'; device.last_seen_at=utcnow(); db.commit()
                    from .network_lab import interrupt_device
                    interrupt_device(db,project_id,device_id)
                    if device.agent_version=='browser-demo':
                        from .browser_demo import browser_disconnected
                        browser_disconnected(db,device)
                    await hub.broadcast(project_id,{'type':'demo.update','kind':'device','id':device_id})
