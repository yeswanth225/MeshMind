"""Role-scoped production workspaces, composed from the established services."""
import base64
from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..security import current_user
from ..models import (User,Device,Task,TaskActivity,AgentEvent,Invitation,WorkerProfile,
    DistributedWorkload,DistributedWorkItem,WorkloadEvent,WorkloadArtifact,TaskArtifact,ValidationResult,utcnow)
from .. import services,task_service as ts
from ..config import settings
from ..schemas import DeviceOut,MemberOut
from ..task_schemas import TaskOut
from .workloads import list_workloads,artifact_data

router=APIRouter(prefix='/api/v1',tags=['workspaces'])

class WorkspaceDevice(DeviceOut):
    email:str
    kind:str
    cpu_utilization:float|None=None
    cpu_cores:int|None=None
    total_memory_bytes:int|None=None
    available_memory_bytes:int|None=None

class WorkloadSummary(BaseModel):
    id:str;project_id:str;title:str;handler_id:str;status:str;priority:int;input_count:int
    completed_images:int;retry_count:int;created_at:datetime;completed_at:datetime|None
    counts:dict[str,int]

class WorkspaceActivity(BaseModel):
    id:str;event_type:str;timestamp:datetime;device_id:str|None=None;task_id:str|None=None
    summary:str

class WorkspaceOut(BaseModel):
    role:Literal['HOST','DEVELOPER','QA']
    project_id:str
    user_id:str
    devices:list[WorkspaceDevice]
    members:list[MemberOut]
    tasks:list[TaskOut]
    workloads:list[WorkloadSummary]
    activity:list[WorkspaceActivity]
    metrics:dict[str,int]

def scope_queries(db,project_id,user_id):
    member=services.membership(db,project_id,user_id)
    devices=select(Device).where(Device.project_id==project_id,Device.agent_version!='browser-demo')
    tasks=select(Task).where(Task.project_id==project_id)
    workloads=select(DistributedWorkload).where(DistributedWorkload.project_id==project_id)
    if member.role!='HOST':
        devices=devices.where(Device.user_id==user_id)
        tasks=tasks.where(Task.assigned_user_id==user_id)
        workloads=workloads.where(DistributedWorkload.id.in_(select(DistributedWorkItem.workload_id).where(DistributedWorkItem.assigned_user_id==user_id)))
    return member,devices,tasks,workloads

@router.get('/projects/{project_id}/workspace',response_model=WorkspaceOut)
def workspace(project_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    from .phase2 import members
    member,device_query,task_query,work_query=scope_queries(db,project_id,user.id)
    devices=db.scalars(device_query.order_by(Device.registered_at)).all()
    tasks=db.scalars(task_query.order_by(Task.created_at)).all()
    works=db.scalars(work_query).all()
    device_ids={d.id for d in devices};task_ids={t.id for t in tasks}
    output=[]
    for device in devices:
        profile=db.get(WorkerProfile,device.id)
        fresh=bool(profile and (utcnow()-profile.reported_at.replace(tzinfo=timezone.utc)).total_seconds()<=90)
        output.append({**services.device_output(device,db),'email':db.get(User,device.user_id).email,'kind':'AGENT',
            'cpu_utilization':None,'cpu_cores':profile.cpu_cores if fresh else None,
            'total_memory_bytes':profile.total_memory_bytes if fresh else None,'available_memory_bytes':profile.available_memory_bytes if fresh else None})
    events=select(AgentEvent).where(AgentEvent.project_id==project_id)
    if member.role!='HOST':events=events.where(AgentEvent.user_id==user.id)
    activity=[{'id':e.event_id,'event_type':e.event_type,'timestamp':e.timestamp,'device_id':e.device_id,'summary':e.event_type.replace('.',' ')} for e in db.scalars(events.order_by(AgentEvent.received_at.desc()).limit(100)).all()]
    for event in db.scalars(select(TaskActivity).where(TaskActivity.task_id.in_(task_ids)).order_by(TaskActivity.created_at.desc()).limit(100)).all():
        activity.append({'id':event.id,'event_type':'task.'+event.action.lower(),'timestamp':event.created_at,'task_id':event.task_id,'summary':event.action.replace('_',' ')})
    query=select(WorkloadEvent).where(WorkloadEvent.workload_id.in_([w.id for w in works]))
    if member.role!='HOST':query=query.where(WorkloadEvent.device_id.in_(device_ids))
    for event in db.scalars(query.order_by(WorkloadEvent.created_at.desc()).limit(100)).all():
        activity.append({'id':event.id,'event_type':event.event_type.lower(),'timestamp':event.created_at,'device_id':event.device_id,'summary':event.event_type.replace('_',' ')})
    if member.role=='HOST':
        for invite in db.scalars(select(Invitation).where(Invitation.project_id==project_id,Invitation.kind=='MEMBER').order_by(Invitation.created_at.desc()).limit(50)).all():
            activity.append({'id':invite.id,'event_type':'invitation.created','timestamp':invite.created_at,'summary':'Member invitation created'})
            if invite.revoked_at:activity.append({'id':invite.id+'-revoke','event_type':'invitation.revoked','timestamp':invite.revoked_at,'summary':'Member invitation revoked'})
    enrolled=[d for d in output if d['agent_enrollment_status']=='ENROLLED']
    online=sum(d['connection_status']=='CONNECTED' for d in enrolled)
    return {'role':member.role,'project_id':project_id,'user_id':user.id,'devices':output,'tasks':[ts.output(db,t) for t in tasks],
        'members':members(project_id,user,db),'workloads':list_workloads(project_id,user,db),
        'activity':sorted(activity,key=lambda e:e['timestamp'].replace(tzinfo=timezone.utc),reverse=True)[:100],
        'metrics':{'enrolled_devices':len(enrolled),'online_devices':online,'offline_devices':len(enrolled)-online,
        'active_workloads':sum(w.status not in {'COMPLETED','FAILED','CANCELLED'} for w in works),'completed_workloads':sum(w.status=='COMPLETED' for w in works),'failed_workloads':sum(w.status=='FAILED' for w in works)}}

class ConnectivityOut(BaseModel):
    host_addresses:list[str]
    coordinator_port:int
    coordinator_url:str
    frontend_url:str|None
    health:Literal['ok']
    lan_enabled:bool
    checked_at:datetime

@router.get('/projects/{project_id}/connectivity',response_model=ConnectivityOut)
def connectivity(project_id:str,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    services.host(db,project_id,user.id)
    from .network_lab import lan_addresses
    origins=[o.strip() for o in settings.cors_origins.split(',') if o.strip()]
    origin=request.headers.get('origin')
    return {'host_addresses':lan_addresses(),'coordinator_port':settings.bind_port,'coordinator_url':str(request.base_url).rstrip('/'),
        'frontend_url':origin if origin in origins else (origins[0] if origins else None),'health':'ok',
        'lan_enabled':settings.bind_host=='0.0.0.0','checked_at':utcnow()}

class MemberAction(BaseModel):
    action:Literal['accept','reject','start','progress','submit']
    reason:str=Field(default='',max_length=500)
    progress:int|None=Field(default=None,ge=0,le=99)
    validation_result_id:str|None=None

@router.post('/tasks/{task_id}/member-action',response_model=TaskOut)
async def member_action(task_id:str,body:MemberAction,user:User=Depends(current_user),db:Session=Depends(get_db)):
    task=ts.task_for_member(db,task_id,user.id)
    if task.assigned_user_id!=user.id:raise HTTPException(403,'Only the assignee can perform this action')
    if task.status=='PENDING_ACCEPTANCE' and task.lease_expires_at and task.lease_expires_at.replace(tzinfo=timezone.utc)<=utcnow():raise HTTPException(409,'Assignment expired; ask the host to reassign')
    expected={'accept':'PENDING_ACCEPTANCE','reject':'PENDING_ACCEPTANCE','start':'ACCEPTED','progress':'IN_PROGRESS','submit':'IN_PROGRESS'}
    if task.status!=expected[body.action]:raise HTTPException(409,'Task is not ready for this action')
    if body.action=='reject' and not body.reason.strip():raise HTTPException(422,'A rejection reason is required')
    if body.action=='progress':
        if body.progress is None:raise HTTPException(422,'Progress is required')
        if task.progress is not None and body.progress<task.progress:raise HTTPException(409,'Progress cannot move backwards')
        task.progress=body.progress
    elif body.action=='submit':
        result=db.get(ValidationResult,body.validation_result_id) if body.validation_result_id else None
        device=db.get(Device,result.device_id) if result else None
        if not result or result.project_id!=task.project_id or result.task_id!=task.id or result.status!='PASSED' or not device or device.user_id!=user.id or task.assigned_device_id not in (None,device.id):
            raise HTTPException(422,'Submission requires a persisted PASSED validation for this task and assigned device')
        ts.transition(db,task,user.id,'SUBMITTED_FOR_REVIEW')
    else:ts.transition(db,task,user.id,{'accept':'ACCEPTED','reject':'REJECTED','start':'IN_PROGRESS'}[body.action])
    ts.activity(db,task,user.id,'MEMBER_'+body.action.upper(),{'reason':body.reason,'validation_result_id':body.validation_result_id,'progress':body.progress})
    db.commit()
    from .agent import hub
    await hub.broadcast(task.project_id,{'type':'task.updated','task_id':task.id})
    return ts.output(db,task)

def authorized_artifacts(db,project_id,user_id):
    member,_,tasks,_=scope_queries(db,project_id,user_id)
    task_ids=list(db.scalars(tasks.with_only_columns(Task.id)).all())
    files=list(db.scalars(select(TaskArtifact).where(TaskArtifact.project_id==project_id,TaskArtifact.task_id.in_(task_ids))).all())
    query=select(WorkloadArtifact).join(DistributedWorkload).where(DistributedWorkload.project_id==project_id)
    if member.role!='HOST':
        own=db.scalars(select(DistributedWorkItem).where(DistributedWorkItem.assigned_user_id==user_id)).all()
        input_ids={key for item in own for key in item.input_artifact_ids}
        from sqlalchemy import or_
        query=query.where(or_(WorkloadArtifact.id.in_(input_ids),WorkloadArtifact.work_item_id.in_([i.id for i in own])))
    return files,list(db.scalars(query).all())

@router.get('/projects/{project_id}/artifacts')
def artifacts(project_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    tasks,works=authorized_artifacts(db,project_id,user.id)
    return [{'kind':'task','id':r.id,'file_name':r.file_name,'direction':r.direction,'sha256':r.sha256,'size_bytes':r.size_bytes,'task_id':r.task_id,'verification':'CHECKSUM_VERIFIED','created_at':r.created_at} for r in tasks]+[
        {**artifact_data(r),'kind':'workload','verification':'COORDINATOR_VERIFIED' if r.direction=='OUTPUT' else 'CHECKSUM_VERIFIED'} for r in works]

@router.get('/projects/{project_id}/artifacts/{kind}/{artifact_id}')
def artifact(project_id:str,kind:Literal['task','workload'],artifact_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    tasks,works=authorized_artifacts(db,project_id,user.id)
    row=next((r for r in (tasks if kind=='task' else works) if r.id==artifact_id),None)
    if not row:raise HTTPException(404,'Artifact not found')
    import hashlib
    if hashlib.sha256(row.content).hexdigest()!=row.sha256:raise HTTPException(409,'Stored artifact checksum mismatch')
    return {'id':row.id,'file_name':row.file_name,'sha256':row.sha256,'content_base64':base64.b64encode(row.content).decode('ascii')}
