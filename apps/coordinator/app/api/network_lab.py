"""Small, fixed-command LAN demonstration on the existing authenticated stream."""
import ipaddress
import socket
import json
from datetime import timezone
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User, Device, AgentWorkspace, DemoMessage, DemoJob, DemoBatch, utcnow
from ..security import current_user
from ..services import membership, host, device_output
from ..config import settings
from ..models import AgentEvent

router=APIRouter(prefix='/api/v1/projects/{project_id}/network-lab',tags=['network lab'])
DB=Annotated[Session,Depends(get_db)]
Current=Annotated[User,Depends(current_user)]
IMAGES=[f'image-{n:02d}.png' for n in range(1,11)]

def iso(value):
    return value.replace(tzinfo=timezone.utc).isoformat() if value else None

class MessageIn(BaseModel):
    device_id:str
    content:str=Field(default='Hello worker, this is the MeshMind Coordinator.',min_length=1,max_length=300)

def lan_addresses():
    try: values=socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError: values=[]
    return sorted({value for value in values if ipaddress.ip_address(value).is_private and not ipaddress.ip_address(value).is_loopback and not ipaddress.ip_address(value).is_link_local})

def message_data(row):
    return {'id':row.id,'project_id':row.project_id,'device_id':row.device_id,'sender_id':row.sender_id,'content':row.content,
            'response':row.response,'status':row.status,'sent_at':iso(row.sent_at),'received_at':iso(row.received_at),'latency_ms':row.latency_ms}

def job_data(db,row):
    batches=db.scalars(select(DemoBatch).where(DemoBatch.job_id==row.id).order_by(DemoBatch.assigned_at,DemoBatch.id)).all()
    return {'id':row.id,'project_id':row.project_id,'status':row.status,'created_at':iso(row.created_at),'completed_at':iso(row.completed_at),
            'batches':[{'id':b.id,'device_id':b.device_id,'workspace_id':b.workspace_id,'image_names':b.image_names,'results':b.results,
                        'status':b.status,'processed_count':b.processed_count,'error':b.error,'assigned_at':iso(b.assigned_at),'completed_at':iso(b.completed_at)} for b in batches]}

@router.get('')
def overview(project_id:str,user:Current,db:DB):
    membership(db,project_id,user.id)
    from .agent import hub
    devices=db.scalars(select(Device).where(Device.project_id==project_id,Device.deactivated_at.is_(None))).all()
    messages=db.scalars(select(DemoMessage).where(DemoMessage.project_id==project_id).order_by(DemoMessage.sent_at.desc()).limit(30)).all()
    jobs=db.scalars(select(DemoJob).where(DemoJob.project_id==project_id).order_by(DemoJob.created_at.desc()).limit(15)).all()
    heartbeats={}
    for event in db.scalars(select(AgentEvent).where(AgentEvent.project_id==project_id,AgentEvent.event_type=='device.heartbeat').order_by(AgentEvent.received_at.desc()).limit(500)).all():
        heartbeats.setdefault(event.device_id,event.received_at)
    completed={d.id:db.query(DemoBatch).filter(DemoBatch.device_id==d.id,DemoBatch.status=='COMPLETED').count() for d in devices}
    return {'host_addresses':lan_addresses(),'port':settings.bind_port,'lan_enabled':settings.bind_host=='0.0.0.0','devices':[{**device_output(d,db),'last_seen_at':iso(d.last_seen_at),'registered_at':iso(d.registered_at),'last_heartbeat':iso(heartbeats.get(d.id)),'completed_demo_batches':completed[d.id]} for d in devices],
            'messages':[message_data(m) for m in messages],'jobs':[job_data(db,j) for j in jobs]}

@router.post('/messages',status_code=201)
async def send_message(project_id:str,body:MessageIn,user:Current,db:DB):
    host(db,project_id,user.id)
    from .agent import hub
    device=db.get(Device,body.device_id)
    if not device or device.project_id!=project_id or not hub.has_device(project_id,device.id): raise HTTPException(409,'Selected worker is not connected')
    row=DemoMessage(project_id=project_id,device_id=device.id,sender_id=user.id,content=body.content)
    db.add(row);db.commit();db.refresh(row)
    if not await hub.send_device(project_id,device.id,{'type':'demo.message','message_id':row.id,'content':row.content}):
        row.status='INTERRUPTED';db.commit()
    return message_data(row)

@router.post('/jobs',status_code=201)
async def create_job(project_id:str,user:Current,db:DB):
    host(db,project_id,user.id)
    from .agent import hub
    devices=db.scalars(select(Device).where(Device.project_id==project_id,Device.deactivated_at.is_(None))).all()
    eligible=[]
    for device in devices:
        if not hub.has_device(project_id,device.id): continue
        workspace=db.scalar(select(AgentWorkspace).where(AgentWorkspace.device_id==device.id,AgentWorkspace.project_id==project_id).order_by(AgentWorkspace.last_reported_at.desc()))
        if workspace and workspace.status=='READY': eligible.append((device,workspace))
    if not eligible: raise HTTPException(409,'No connected worker with a registered ready workspace')
    job=DemoJob(project_id=project_id,created_by=user.id)
    db.add(job);db.flush()
    batches=[]
    for index,(device,workspace) in enumerate(eligible[:10]):
        names=IMAGES[index::len(eligible[:10])]
        if not names: continue
        batch=DemoBatch(job_id=job.id,project_id=project_id,device_id=device.id,workspace_id=workspace.workspace_id,image_names=names)
        db.add(batch);batches.append(batch)
    db.commit()
    for batch in batches:
        if not await hub.send_device(project_id,batch.device_id,{'type':'demo.batch','job_id':job.id,'batch_id':batch.id,'workspace_id':batch.workspace_id,'image_names':batch.image_names}):
            batch.status='INTERRUPTED';batch.error='Worker disconnected before dispatch';batch.completed_at=utcnow()
    refresh_job(db,job.id)
    db.commit()
    return job_data(db,job)

def refresh_job(db:Session,job_id:str):
    job=db.get(DemoJob,job_id)
    db.flush()
    states=[r for r in db.scalars(select(DemoBatch.status).where(DemoBatch.job_id==job_id)).all()]
    if states and all(s=='COMPLETED' for s in states): job.status='COMPLETED';job.completed_at=utcnow()
    elif any(s in {'FAILED','INTERRUPTED'} for s in states): job.status='INTERRUPTED';job.completed_at=utcnow()

def receive_reply(db:Session,device:Device,frame:dict):
    if len(json.dumps(frame))>10000: raise ValueError('Demo reply too large')
    kind=frame.get('type')
    if kind=='demo.message.reply':
        row=db.get(DemoMessage,frame.get('message_id'))
        if not row or row.project_id!=device.project_id or row.device_id!=device.id or row.status!='SENT': raise ValueError('Invalid message reply')
        response=frame.get('response')
        if not isinstance(response,str) or len(response)>300: raise ValueError('Invalid response')
        row.response=response;row.status='ACKNOWLEDGED';row.received_at=utcnow()
        row.latency_ms=max(0,int((row.received_at-row.sent_at.replace(tzinfo=timezone.utc)).total_seconds()*1000))
        payload={'type':'demo.update','kind':'message','id':row.id}
    elif kind in {'demo.batch.started','demo.batch.progress','demo.batch.result'}:
        row=db.get(DemoBatch,frame.get('batch_id'))
        if not row or row.project_id!=device.project_id or row.device_id!=device.id or row.status not in {'ASSIGNED','RUNNING'}: raise ValueError('Invalid batch reply')
        if kind=='demo.batch.started':
            row.status='RUNNING'
        elif kind=='demo.batch.progress':
            count=frame.get('processed_count')
            if not isinstance(count,int) or count<row.processed_count or count>len(row.image_names): raise ValueError('Invalid batch progress')
            row.status='RUNNING';row.processed_count=count
        else:
            if frame.get('status')=='COMPLETED':
                results=frame.get('results')
                if not isinstance(results,list) or len(results)!=len(row.image_names) or {r.get('name') for r in results if isinstance(r,dict)}!=set(row.image_names): raise ValueError('Invalid image results')
                if any(not isinstance(r.get('width'),int) or not isinstance(r.get('height'),int) or not isinstance(r.get('size_bytes'),int) or min(r['width'],r['height'],r['size_bytes'])<1 for r in results): raise ValueError('Invalid image metadata')
                row.results=results;row.processed_count=len(results);row.status='COMPLETED'
            else:
                row.status='FAILED';row.error=str(frame.get('error') or 'Worker failed')[:300]
            row.completed_at=utcnow();refresh_job(db,row.job_id)
        payload={'type':'demo.update','kind':'job','id':row.job_id}
    else: raise ValueError('Unsupported demo reply')
    device.last_seen_at=utcnow();db.commit()
    return payload

def interrupt_device(db:Session,project_id:str,device_id:str):
    for row in db.scalars(select(DemoMessage).where(DemoMessage.project_id==project_id,DemoMessage.device_id==device_id,DemoMessage.status=='SENT')).all(): row.status='INTERRUPTED'
    jobs=set()
    for row in db.scalars(select(DemoBatch).where(DemoBatch.project_id==project_id,DemoBatch.device_id==device_id,DemoBatch.status.in_(['ASSIGNED','RUNNING']))).all():
        row.status='INTERRUPTED';row.error='Worker disconnected before completion';row.completed_at=utcnow();jobs.add(row.job_id)
    db.flush()
    for job_id in jobs: refresh_job(db,job_id)
    db.commit()
