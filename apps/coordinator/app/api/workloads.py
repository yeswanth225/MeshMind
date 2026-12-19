"""Persistent distributed image workloads using the authenticated local-agent channel."""
import base64
import binascii
from datetime import timedelta
import hashlib
import tempfile
import json
import re
import zipfile

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from starlette.background import BackgroundTask
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (User, Device, DistributedWorkload, DistributedWorkItem,
                      WorkloadArtifact, WorkloadEvent, WorkerProfile, utcnow)
from ..security import current_user
from ..services import host, membership, device_output
from ..api.agent import device_from_header, hub
from ..workload_schemas import (WorkloadCreateIn, WorkloadInputIn, WorkerCapacityIn,
    WorkItemLeaseIn, WorkItemProgressIn, WorkItemFailureIn, WorkItemOutputIn)
from ..workload_service import (MAX_AGENT_SLOTS, MAX_IMAGES, MAX_IMAGE_BYTES,
    MAX_WORKLOAD_BYTES, MAX_ATTEMPTS, LEASE_SECONDS, WORKER_PROFILE_TTL,
    assignment_payload, claim_next, event, item_out, lease_token, png_info,
    recover_expired, refresh_workload, valid_lease)

router=APIRouter(prefix='/api/v1',tags=['distributed workloads'])

def get_workload(db:Session,workload_id:str)->DistributedWorkload:
    row=db.get(DistributedWorkload,workload_id)
    if not row:raise HTTPException(404,'Workload not found')
    return row

def require_lease(db:Session,device:Device,item_id:str,token:str)->tuple[DistributedWorkItem,DistributedWorkload]:
    item=db.get(DistributedWorkItem,item_id)
    if not item or not valid_lease(item,device,token):raise HTTPException(409,'Work item lease is invalid or expired')
    workload=db.get(DistributedWorkload,item.workload_id)
    if not workload or workload.status in {'CANCELLED','COMPLETED','FAILED'}:raise HTTPException(409,'Workload is not accepting worker activity')
    return item,workload

def artifact_data(row:WorkloadArtifact)->dict:
    return {'id':row.id,'workload_id':row.workload_id,'work_item_id':row.work_item_id,'device_id':row.device_id,
            'direction':row.direction,'file_name':row.file_name,'sha256':row.sha256,'size_bytes':row.size_bytes,
            'metadata':row.metadata_json,'created_at':row.created_at}

def workload_data(db:Session,row:DistributedWorkload,user_id:str|None=None)->dict:
    items=db.scalars(select(DistributedWorkItem).where(DistributedWorkItem.workload_id==row.id).order_by(DistributedWorkItem.sequence)).all()
    counts={state:sum(1 for item in items if item.status==state) for state in ('QUEUED','ASSIGNED','ACCEPTED','RUNNING','COMPLETED','FAILED','CANCELLED')}
    devices=db.scalars(select(Device).where(Device.project_id==row.project_id,Device.deactivated_at.is_(None))).all()
    if user_id:
        items=[item for item in items if item.assigned_user_id==user_id]
        devices=[device for device in devices if device.user_id==user_id]
        counts={state:sum(item.status==state for item in items) for state in counts}
    worker_ids={item.assigned_device_id for item in items if item.assigned_device_id}|{device.id for device in devices}
    worker_rows=[]
    for device_id in sorted(worker_ids):
        device=db.get(Device,device_id);profile=db.get(WorkerProfile,device_id)
        owned=[item for item in items if item.assigned_device_id==device_id]
        connected=device_output(device,db)['connection_status'] if device else 'OFFLINE'
        active_count=sum(1 for item in owned if item.status in {'ASSIGNED','ACCEPTED','RUNNING'})
        supports=bool(profile and row.handler_id in (profile.handler_ids or []))
        worker_rows.append({'device_id':device_id,'device_name':device.device_name if device else 'Unknown device',
            'user_id':device.user_id if device else None,'connection_status':connected,
            'available':bool(device and profile and connected=='CONNECTED' and supports and active_count<profile.max_concurrency and
                device.last_seen_at.replace(tzinfo=utcnow().tzinfo)>=utcnow()-WORKER_PROFILE_TTL and
                profile.reported_at.replace(tzinfo=utcnow().tzinfo)>=utcnow()-WORKER_PROFILE_TTL),
            'max_concurrency':profile.max_concurrency if profile else 0,
            'cpu_cores':profile.cpu_cores if profile else None,
            'available_memory_bytes':profile.available_memory_bytes if profile else None,
            'assigned_count':len(owned),'completed_count':sum(1 for item in owned if item.status=='COMPLETED'),
            'running_count':sum(1 for item in owned if item.status=='RUNNING'),
            'progress_units':sum(item.completed_units for item in owned if item.status=='RUNNING'),
            'total_units':sum(item.total_units for item in owned if item.status in {'ASSIGNED','ACCEPTED','RUNNING','COMPLETED'}),
            'handler_supported':supports,'free_slots':max(0,(profile.max_concurrency if profile else 0)-active_count)})
    events=db.scalars(select(WorkloadEvent).where(WorkloadEvent.workload_id==row.id).order_by(WorkloadEvent.created_at.desc()).limit(100)).all()
    if user_id:events=[e for e in events if e.device_id in worker_ids and e.device_id is not None]
    return {'id':row.id,'project_id':row.project_id,'created_by':row.created_by,'title':row.title,'handler_id':row.handler_id,
        'status':row.status,'priority':row.priority,'batch_size':row.batch_size,'max_concurrency':row.max_concurrency,
        'options':{k:v for k,v in row.options.items() if not user_id or k!='eligible_device_ids'},'input_count':sum(i.total_units for i in items) if user_id else row.input_count,'total_input_bytes':0 if user_id else row.total_input_bytes,
        'retry_count':sum(max(0,i.attempt_count-1) for i in items) if user_id else row.retry_count,'result_manifest':[entry for item in items for entry in item.output_manifest] if user_id else row.result_manifest,'error_summary':None if user_id else row.error_summary,
        'created_at':row.created_at,'started_at':row.started_at,'updated_at':row.updated_at,'completed_at':row.completed_at,
        'counts':counts,'items':[item_out(item) for item in items],'workers':worker_rows,
        'events':[{'id':e.id,'work_item_id':e.work_item_id,'device_id':e.device_id,'actor_id':e.actor_id,'event_type':e.event_type,'details':e.details,'created_at':e.created_at} for e in events]}

def check_worker_device(db:Session,authorization:str|None)->Device:
    device=device_from_header(db,authorization)
    if not hub.has_device(device.project_id,device.id):raise HTTPException(409,'An authenticated live agent connection is required')
    return device

@router.post('/projects/{project_id}/workloads',status_code=201)
def create_workload(project_id:str,body:WorkloadCreateIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    host(db,project_id,user.id)
    if body.eligible_device_ids:
        devices=db.scalars(select(Device).where(Device.id.in_(body.eligible_device_ids),Device.project_id==project_id,Device.deactivated_at.is_(None))).all()
        if len({d.id for d in devices})!=len(set(body.eligible_device_ids)):raise HTTPException(422,'Select registered workers from this project')
    row=DistributedWorkload(project_id=project_id,created_by=user.id,title=body.title,handler_id='image.resize.v1',status='UPLOADING',priority=body.priority,batch_size=body.batch_size,max_concurrency=body.max_concurrency,options={'max_width':body.max_width,'max_height':body.max_height,'operation':'contain-resize'})
    db.add(row);db.flush();event(db,row.id,'WORKLOAD_CREATED',actor_id=user.id,details={'handler_id':row.handler_id,'priority':row.priority});db.commit();db.refresh(row)
    if body.eligible_device_ids:
        row.options={**row.options,'eligible_device_ids':sorted(set(body.eligible_device_ids))};db.commit()
    return workload_data(db,row)

@router.get('/projects/{project_id}/workloads')
def list_workloads(project_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    member=membership(db,project_id,user.id)
    query=select(DistributedWorkload).where(DistributedWorkload.project_id==project_id)
    if member.role!='HOST':query=query.where(DistributedWorkload.id.in_(select(DistributedWorkItem.workload_id).where(DistributedWorkItem.assigned_user_id==user.id)))
    rows=db.scalars(query.order_by(DistributedWorkload.created_at.desc()).limit(100)).all()
    values=[]
    for row in rows:
        if member.role!='HOST':
            detail=workload_data(db,row,user.id)
            values.append({key:detail[key] for key in ('id','project_id','title','handler_id','status','priority','input_count','retry_count','created_at','completed_at','counts')}|{'completed_images':len(detail['result_manifest'])})
            continue
        counts={state:db.scalar(select(func.count()).select_from(DistributedWorkItem).where(DistributedWorkItem.workload_id==row.id,DistributedWorkItem.status==state)) or 0 for state in ('QUEUED','ASSIGNED','ACCEPTED','RUNNING','COMPLETED','FAILED','CANCELLED')}
        values.append({'id':row.id,'project_id':row.project_id,'title':row.title,'handler_id':row.handler_id,'status':row.status,
            'priority':row.priority,'input_count':row.input_count,'completed_images':len(row.result_manifest or []),
            'retry_count':row.retry_count,'created_at':row.created_at,
            'completed_at':row.completed_at,'counts':counts})
    return values

@router.get('/workloads/{workload_id}')
def workload_detail(workload_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    row=get_workload(db,workload_id);member=membership(db,row.project_id,user.id)
    if member.role!='HOST' and not db.scalar(select(DistributedWorkItem.id).where(DistributedWorkItem.workload_id==row.id,DistributedWorkItem.assigned_user_id==user.id)):
        raise HTTPException(404,'Workload not found')
    return workload_data(db,row,None if member.role=='HOST' else user.id)

@router.post('/workloads/{workload_id}/inputs',status_code=201)
def upload_input(workload_id:str,body:WorkloadInputIn,response:Response,user:User=Depends(current_user),db:Session=Depends(get_db)):
    workload=get_workload(db,workload_id);host(db,workload.project_id,user.id)
    if workload.status!='UPLOADING':raise HTTPException(409,'Inputs can only be added before the workload is started')
    try:data=base64.b64decode(body.content_base64,validate=True)
    except (ValueError,binascii.Error):raise HTTPException(422,'Invalid base64 image')
    if len(data)>MAX_IMAGE_BYTES:raise HTTPException(413,'Image exceeds the 5 MiB per-file limit')
    if hashlib.sha256(data).hexdigest()!=body.sha256:raise HTTPException(422,'Input image checksum mismatch')
    try:info=png_info(data)
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc
    existing=db.scalar(select(WorkloadArtifact).where(WorkloadArtifact.workload_id==workload.id,WorkloadArtifact.direction=='INPUT',WorkloadArtifact.file_name==body.file_name))
    if existing:
        if existing.sha256!=body.sha256:raise HTTPException(409,'An input with this filename already has different content')
        response.status_code=200;return artifact_data(existing)
    if workload.input_count>=MAX_IMAGES:raise HTTPException(413,f'Workloads are limited to {MAX_IMAGES} images')
    if workload.total_input_bytes+len(data)>MAX_WORKLOAD_BYTES:raise HTTPException(413,'Workload exceeds the 500 MiB total input limit')
    artifact=WorkloadArtifact(workload_id=workload.id,uploaded_by=user.id,direction='INPUT',file_name=body.file_name,sha256=body.sha256,size_bytes=len(data),content=data,metadata_json=info)
    db.add(artifact);workload.input_count+=1;workload.total_input_bytes+=len(data);workload.updated_at=utcnow()
    event(db,workload.id,'INPUT_UPLOADED',actor_id=user.id,details={'file_name':body.file_name,'sha256':body.sha256,'size_bytes':len(data)})
    db.commit();db.refresh(artifact);return artifact_data(artifact)

@router.post('/workloads/{workload_id}/start')
async def start_workload(workload_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    workload=get_workload(db,workload_id);host(db,workload.project_id,user.id)
    if workload.status!='UPLOADING':raise HTTPException(409,'Workload is already started')
    inputs=db.scalars(select(WorkloadArtifact).where(WorkloadArtifact.workload_id==workload.id,WorkloadArtifact.direction=='INPUT').order_by(WorkloadArtifact.created_at,WorkloadArtifact.id)).all()
    if not inputs:raise HTTPException(422,'Upload at least one validated PNG before starting')
    if len(inputs)!=workload.input_count:raise HTTPException(409,'Input inventory is incomplete')
    for sequence,start in enumerate(range(0,len(inputs),workload.batch_size)):
        group=inputs[start:start+workload.batch_size]
        item=DistributedWorkItem(workload_id=workload.id,sequence=sequence,input_artifact_ids=[a.id for a in group],status='QUEUED',total_units=len(group))
        db.add(item)
    workload.status='QUEUED';workload.started_at=utcnow();workload.updated_at=utcnow()
    event(db,workload.id,'WORKLOAD_QUEUED',actor_id=user.id,details={'input_count':len(inputs),'batch_count':(len(inputs)+workload.batch_size-1)//workload.batch_size})
    db.commit();db.refresh(workload)
    await hub.broadcast(workload.project_id,{'type':'workload.updated','workload_id':workload.id})
    return workload_data(db,workload)

@router.post('/workloads/{workload_id}/cancel')
async def cancel_workload(workload_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    workload=get_workload(db,workload_id);host(db,workload.project_id,user.id)
    if workload.status in {'COMPLETED','FAILED','CANCELLED'}:raise HTTPException(409,'Workload is already terminal')
    rows=db.scalars(select(DistributedWorkItem).where(DistributedWorkItem.workload_id==workload.id,DistributedWorkItem.status.in_(['QUEUED','ASSIGNED','ACCEPTED','RUNNING']))).all()
    for item in rows:
        item.status='CANCELLED';item.lease_id=None;item.lease_expires_at=None;item.completed_at=utcnow();item.updated_at=utcnow()
        event(db,workload.id,'WORK_ITEM_CANCELLED',item=item,device=db.get(Device,item.assigned_device_id) if item.assigned_device_id else None,actor_id=user.id)
    workload.status='CANCELLED';workload.completed_at=utcnow();workload.updated_at=utcnow();event(db,workload.id,'WORKLOAD_CANCELLED',actor_id=user.id)
    db.commit();await hub.broadcast(workload.project_id,{'type':'workload.updated','workload_id':workload.id})
    return workload_data(db,workload)

@router.get('/workloads/{workload_id}/result.zip')
def workload_result(workload_id:str,user:User=Depends(current_user),db:Session=Depends(get_db)):
    workload=get_workload(db,workload_id);host(db,workload.project_id,user.id)
    if workload.status!='COMPLETED':raise HTTPException(409,'Only a fully verified workload has an aggregate result')
    items=db.scalars(select(DistributedWorkItem).where(DistributedWorkItem.workload_id==workload.id).order_by(DistributedWorkItem.sequence)).all()
    artifact_ids=[entry['artifact_id'] for item in items for entry in item.output_manifest]
    artifacts=db.scalars(select(WorkloadArtifact).where(WorkloadArtifact.id.in_(artifact_ids),WorkloadArtifact.direction=='OUTPUT')).all()
    if len(artifacts)!=len(artifact_ids):raise HTTPException(409,'Verified output inventory is incomplete')
    bundle=tempfile.SpooledTemporaryFile(max_size=8*1024*1024,mode='w+b')
    with zipfile.ZipFile(bundle,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        archive.writestr('meshmind-result-manifest.json',json.dumps({'workload_id':workload.id,'handler_id':workload.handler_id,'status':workload.status,'inputs':workload.input_count,'results':workload.result_manifest},indent=2))
        for row in artifacts:
            if hashlib.sha256(row.content).hexdigest()!=row.sha256:raise HTTPException(409,f'Output checksum changed for {row.file_name}')
            archive.writestr('resized/'+row.file_name,row.content)
    bundle.seek(0)
    return StreamingResponse(iter(lambda:bundle.read(1024*1024),b''),media_type='application/zip',headers={'Content-Disposition':f'attachment; filename="meshmind-{workload.id}.zip"'},background=BackgroundTask(bundle.close))

@router.post('/agents/workloads/capacity')
def report_capacity(body:WorkerCapacityIn,authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    device=device_from_header(db,authorization)
    profile=db.get(WorkerProfile,device.id)
    if profile is None:profile=WorkerProfile(device_id=device.id)
    profile.max_concurrency=min(body.max_concurrency,MAX_AGENT_SLOTS)
    profile.handler_ids=list(dict.fromkeys(body.handler_ids))
    profile.cpu_cores=body.cpu_cores;profile.total_memory_bytes=body.total_memory_bytes
    profile.available_memory_bytes=body.available_memory_bytes;profile.reported_at=utcnow()
    if profile.available_memory_bytes<128*1024*1024:profile.max_concurrency=0
    db.add(profile);device.last_seen_at=utcnow();db.commit()
    return {'device_id':device.id,'max_concurrency':profile.max_concurrency,'handler_ids':profile.handler_ids,'reported_at':profile.reported_at}

@router.get('/agents/workloads/assignments')
def active_assignments(authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    device=check_worker_device(db,authorization);recover_expired(db,device.project_id)
    rows=db.scalars(select(DistributedWorkItem).where(DistributedWorkItem.assigned_device_id==device.id,DistributedWorkItem.status.in_(['ASSIGNED','ACCEPTED','RUNNING'])).order_by(DistributedWorkItem.assigned_at)).all()
    return [assignment_payload(db,item,db.get(DistributedWorkload,item.workload_id),device) for item in rows]

@router.post('/agents/workloads/claim')
def claim_assignment(authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    device=check_worker_device(db,authorization);recover_expired(db,device.project_id)
    result=claim_next(db,device)
    if result is None:return {'assignment':None}
    item,workload,_=result
    return {'assignment':assignment_payload(db,item,workload,device)}

@router.get('/agents/work-items/{item_id}/inputs/{artifact_id}')
def download_work_input(item_id:str,artifact_id:str,lease_token:str=Header(alias='X-Work-Lease'),authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    device=check_worker_device(db,authorization);item,workload=require_lease(db,device,item_id,lease_token)
    if item.status not in {'ASSIGNED','ACCEPTED','RUNNING'} or artifact_id not in item.input_artifact_ids:raise HTTPException(404,'Input is not assigned to this work item')
    row=db.scalar(select(WorkloadArtifact).where(WorkloadArtifact.id==artifact_id,WorkloadArtifact.workload_id==workload.id,WorkloadArtifact.direction=='INPUT'))
    if not row:raise HTTPException(404,'Input artifact not found')
    if hashlib.sha256(row.content).hexdigest()!=row.sha256:raise HTTPException(409,'Stored input checksum mismatch')
    return {**artifact_data(row),'content_base64':base64.b64encode(row.content).decode('ascii')}

@router.post('/agents/work-items/{item_id}/accept')
async def accept_item(item_id:str,body:WorkItemLeaseIn,authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    device=check_worker_device(db,authorization);item,workload=require_lease(db,device,item_id,body.lease_token)
    if item.status!='ASSIGNED':raise HTTPException(409,'Work item is no longer awaiting acceptance')
    item.status='ACCEPTED';item.lease_expires_at=utcnow()+timedelta(seconds=LEASE_SECONDS);item.updated_at=utcnow()
    event(db,workload.id,'WORK_ITEM_ACCEPTED',item=item,device=device);db.commit();await hub.broadcast(workload.project_id,{'type':'workload.updated','workload_id':workload.id})
    return item_out(item)

@router.post('/agents/work-items/{item_id}/reject')
async def reject_item(item_id:str,body:WorkItemFailureIn,authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    device=check_worker_device(db,authorization);item,workload=require_lease(db,device,item_id,body.lease_token)
    if item.status!='ASSIGNED':raise HTTPException(409,'Only an unaccepted assignment can be rejected')
    item.status='QUEUED';item.failure_reason=body.reason;item.assigned_device_id=None;item.assigned_user_id=None;item.lease_id=None;item.lease_expires_at=None;item.updated_at=utcnow()
    event(db,workload.id,'WORK_ITEM_REJECTED',item=item,device=device,details={'reason':body.reason});refresh_workload(db,workload);db.commit()
    await hub.broadcast(workload.project_id,{'type':'workload.updated','workload_id':workload.id});return {'id':item.id,'status':item.status}

@router.post('/agents/work-items/{item_id}/start')
async def start_item(item_id:str,body:WorkItemLeaseIn,authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    device=check_worker_device(db,authorization);item,workload=require_lease(db,device,item_id,body.lease_token)
    if item.status!='ACCEPTED':raise HTTPException(409,'Accept the work item before starting')
    item.status='RUNNING';item.started_at=utcnow();item.lease_expires_at=utcnow()+timedelta(seconds=LEASE_SECONDS);item.updated_at=utcnow()
    event(db,workload.id,'WORK_ITEM_STARTED',item=item,device=device);refresh_workload(db,workload);db.commit()
    await hub.broadcast(workload.project_id,{'type':'workload.updated','workload_id':workload.id});return item_out(item)

@router.post('/agents/work-items/{item_id}/heartbeat')
def heartbeat_item(item_id:str,body:WorkItemLeaseIn,authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    device=check_worker_device(db,authorization);item,workload=require_lease(db,device,item_id,body.lease_token)
    if item.status not in {'ACCEPTED','RUNNING'}:raise HTTPException(409,'Work item is not active')
    item.lease_expires_at=utcnow()+timedelta(seconds=LEASE_SECONDS);item.updated_at=utcnow();device.last_seen_at=utcnow();db.commit()
    return {'id':item.id,'status':item.status,'lease_expires_at':item.lease_expires_at}

@router.post('/agents/work-items/{item_id}/progress')
async def progress_item(item_id:str,body:WorkItemProgressIn,authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    device=check_worker_device(db,authorization);item,workload=require_lease(db,device,item_id,body.lease_token)
    if item.status!='RUNNING':raise HTTPException(409,'Work item must be running')
    if body.completed_units>item.total_units:raise HTTPException(422,'Progress exceeds the assigned image count')
    if body.completed_units<item.completed_units:raise HTTPException(409,'Progress cannot move backwards')
    durable_outputs=db.scalar(select(func.count()).select_from(WorkloadArtifact).where(WorkloadArtifact.work_item_id==item.id,WorkloadArtifact.direction=='OUTPUT')) or 0
    if body.completed_units!=durable_outputs:raise HTTPException(409,'Progress must match successfully uploaded output artifacts')
    item.completed_units=body.completed_units;item.lease_expires_at=utcnow()+timedelta(seconds=LEASE_SECONDS);item.updated_at=utcnow();device.last_seen_at=utcnow()
    event(db,workload.id,'WORK_ITEM_PROGRESS',item=item,device=device,details={'completed_units':item.completed_units,'total_units':item.total_units,'detail':body.detail})
    db.commit();await hub.broadcast(workload.project_id,{'type':'workload.updated','workload_id':workload.id})
    return item_out(item)

@router.post('/agents/work-items/{item_id}/fail')
async def fail_item(item_id:str,body:WorkItemFailureIn,authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    device=check_worker_device(db,authorization);item,workload=require_lease(db,device,item_id,body.lease_token)
    if item.status not in {'ACCEPTED','RUNNING'}:raise HTTPException(409,'Only accepted or running work can fail')
    db.query(WorkloadArtifact).filter(WorkloadArtifact.work_item_id==item.id,WorkloadArtifact.direction=='OUTPUT').delete(synchronize_session=False)
    item.failure_reason=body.reason;item.completed_units=0;item.output_manifest=[]
    if item.attempt_count<MAX_ATTEMPTS:
        item.status='QUEUED';workload.retry_count+=1;event(db,workload.id,'WORK_ITEM_REQUEUED',item=item,device=device,details={'reason':body.reason,'attempt_count':item.attempt_count})
    else:
        item.status='FAILED';item.completed_at=utcnow();event(db,workload.id,'WORK_ITEM_FAILED',item=item,device=device,details={'reason':body.reason,'attempt_count':item.attempt_count})
    item.assigned_device_id=None;item.assigned_user_id=None;item.lease_id=None;item.lease_expires_at=None;item.updated_at=utcnow()
    refresh_workload(db,workload);db.commit();await hub.broadcast(workload.project_id,{'type':'workload.updated','workload_id':workload.id})
    return item_out(item)

@router.post('/agents/work-items/{item_id}/outputs',status_code=201)
def upload_work_output(item_id:str,body:WorkItemOutputIn,response:Response,authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    device=check_worker_device(db,authorization);item,workload=require_lease(db,device,item_id,body.lease_token)
    if item.status!='RUNNING':raise HTTPException(409,'Work item must be running before uploading results')
    if body.input_artifact_id not in item.input_artifact_ids:raise HTTPException(403,'Input is not part of this assigned batch')
    source=db.get(WorkloadArtifact,body.input_artifact_id)
    try:
        raw=base64.b64decode(body.content_base64,validate=True)
    except (ValueError,binascii.Error):raise HTTPException(422,'Invalid base64 output image')
    if len(raw)>MAX_IMAGE_BYTES:raise HTTPException(413,'Output exceeds the 5 MiB per-file limit')
    if hashlib.sha256(raw).hexdigest()!=body.sha256:raise HTTPException(422,'Output image checksum mismatch')
    try:actual=png_info(raw);source_info=png_info(source.content)
    except (ValueError,AttributeError) as exc:raise HTTPException(422,f'Output image is invalid: {exc}') from exc
    width,height=actual['width'],actual['height'];source_w,source_h=source_info['width'],source_info['height']
    scale=min(1.0,workload.options['max_width']/source_w,workload.options['max_height']/source_h)
    expected=(max(1,int(source_w*scale)),max(1,int(source_h*scale)))
    if (body.input_width,body.input_height)!=(source_w,source_h) or (width,height)!=(expected[0],expected[1]) or (body.output_width,body.output_height)!=(width,height):
        raise HTTPException(422,'Worker output dimensions do not match the verified resize operation')
    output_name=f'{item.sequence:05d}-{source.file_name}'
    existing=db.scalar(select(WorkloadArtifact).where(WorkloadArtifact.workload_id==workload.id,WorkloadArtifact.direction=='OUTPUT',WorkloadArtifact.file_name==output_name))
    if existing:
        if existing.sha256!=body.sha256 or existing.source_artifact_id!=source.id:raise HTTPException(409,'A different result already exists for this batch input')
        response.status_code=200;return artifact_data(existing)
    total_output=db.scalar(select(func.coalesce(func.sum(WorkloadArtifact.size_bytes),0)).where(WorkloadArtifact.workload_id==workload.id,WorkloadArtifact.direction=='OUTPUT')) or 0
    if total_output+len(raw)>MAX_WORKLOAD_BYTES:raise HTTPException(413,'Workload output exceeds the 500 MiB limit')
    metadata={'input_artifact_id':source.id,'input_file_name':source.file_name,'input_sha256':source.sha256,'input_width':source_w,'input_height':source_h,
        'output_width':width,'output_height':height,'processing_ms':body.processing_ms,'verified':True}
    row=WorkloadArtifact(workload_id=workload.id,work_item_id=item.id,source_artifact_id=source.id,device_id=device.id,uploaded_by=device.user_id,
        direction='OUTPUT',file_name=output_name,sha256=body.sha256,size_bytes=len(raw),content=raw,metadata_json=metadata)
    db.add(row);item.updated_at=utcnow();device.last_seen_at=utcnow()
    event(db,workload.id,'OUTPUT_UPLOADED',item=item,device=device,details={'file_name':output_name,'sha256':body.sha256,'size_bytes':len(raw),'verified':True})
    db.commit();db.refresh(row);return artifact_data(row)

@router.post('/agents/work-items/{item_id}/complete')
async def complete_item(item_id:str,body:WorkItemLeaseIn,authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    device=device_from_header(db,authorization);item=db.get(DistributedWorkItem,item_id)
    if item and item.status=='COMPLETED' and item.assigned_device_id==device.id:return item_out(item)
    if not item or not valid_lease(item,device,body.lease_token):raise HTTPException(409,'Work item lease is invalid or expired')
    workload=get_workload(db,item.workload_id)
    if item.status!='RUNNING':raise HTTPException(409,'Only running work can be completed')
    outputs=db.scalars(select(WorkloadArtifact).where(WorkloadArtifact.work_item_id==item.id,WorkloadArtifact.direction=='OUTPUT')).all()
    by_source={row.source_artifact_id:row for row in outputs}
    if len(outputs)!=item.total_units or set(by_source)!=(set(item.input_artifact_ids)):
        raise HTTPException(422,'Batch output is incomplete or contains duplicate input results')
    manifest=[]
    for input_id in item.input_artifact_ids:
        output=by_source[input_id]
        if hashlib.sha256(output.content).hexdigest()!=output.sha256:raise HTTPException(422,'Output checksum verification failed')
        info=png_info(output.content)
        if info['width']!=output.metadata_json['output_width'] or info['height']!=output.metadata_json['output_height'] or not output.metadata_json.get('verified'):
            raise HTTPException(422,'Stored result metadata does not match its image bytes')
        manifest.append({'artifact_id':output.id,'file_name':output.file_name,'sha256':output.sha256,'size_bytes':output.size_bytes,
            'worker_device_id':device.id,'input_artifact_id':input_id,**output.metadata_json})
    item.output_manifest=manifest;item.completed_units=item.total_units;item.status='COMPLETED';item.completed_at=utcnow();item.updated_at=utcnow();item.lease_expires_at=None
    event(db,workload.id,'WORK_ITEM_COMPLETED',item=item,device=device,details={'output_count':len(manifest),'all_checksums_verified':True})
    refresh_workload(db,workload);db.commit();await hub.broadcast(workload.project_id,{'type':'workload.updated','workload_id':workload.id})
    return item_out(item)
