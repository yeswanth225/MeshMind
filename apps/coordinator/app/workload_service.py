"""Durable and deterministic services for the registered distributed workload handlers."""
from datetime import timedelta
import hashlib
import hmac
import secrets
import struct
import zlib

from fastapi import HTTPException
from sqlalchemy import select, update, func
from sqlalchemy.orm import Session

from .models import (DistributedWorkload, DistributedWorkItem, WorkloadArtifact,
                     WorkloadEvent, WorkerProfile, Device, utcnow)
from .security import secret

PNG_SIGNATURE=b'\x89PNG\r\n\x1a\n'
MAX_IMAGE_BYTES=5*1024*1024
MAX_WORKLOAD_BYTES=500*1024*1024
MAX_IMAGES=1000
MAX_IMAGE_PIXELS=16_000_000
MAX_BATCH_SIZE=25
MAX_WORKERS=64
MAX_AGENT_SLOTS=4
MAX_ATTEMPTS=3
LEASE_SECONDS=45
WORKER_PROFILE_TTL=timedelta(seconds=90)

def png_info(data:bytes)->dict:
    """Validate a complete supported PNG stream and return its source dimensions."""
    if len(data)<57 or len(data)>MAX_IMAGE_BYTES or data[:8]!=PNG_SIGNATURE:
        raise ValueError('Expected a PNG image between 57 bytes and 5 MiB')
    offset=8;header=None;compressed=bytearray();saw_end=False
    while offset+12<=len(data):
        size=struct.unpack('>I',data[offset:offset+4])[0]
        end=offset+12+size
        if size>len(data) or end>len(data):raise ValueError('Truncated PNG chunk')
        kind=data[offset+4:offset+8];payload=data[offset+8:offset+8+size]
        checksum=struct.unpack('>I',data[offset+8+size:end])[0]
        if zlib.crc32(kind+payload)&0xffffffff!=checksum:raise ValueError('PNG chunk checksum mismatch')
        if offset==8 and kind!=b'IHDR':raise ValueError('PNG header must be first')
        if kind==b'IHDR':
            if header is not None or size!=13:raise ValueError('Invalid PNG header')
            width,height,depth,color,compression,filter_method,interlace=struct.unpack('>IIBBBBB',payload)
            if not width or not height or width*height>MAX_IMAGE_PIXELS:raise ValueError('PNG dimensions exceed the processing limit')
            if depth!=8 or color not in (0,2,4,6) or compression!=0 or filter_method!=0 or interlace!=0:
                raise ValueError('Only 8-bit non-interlaced grayscale, grayscale-alpha, RGB, and RGBA PNGs are supported')
            header={'width':width,'height':height,'color_type':color}
        elif kind==b'IDAT':
            if header is None or saw_end:raise ValueError('Invalid PNG image data ordering')
            compressed.extend(payload)
            if len(compressed)>MAX_IMAGE_BYTES:raise ValueError('PNG compressed data limit exceeded')
        elif kind==b'IEND':
            if size!=0:raise ValueError('Invalid PNG end chunk')
            saw_end=True;offset=end;break
        offset=end
    if not header or not compressed or not saw_end or offset!=len(data):raise ValueError('Incomplete PNG image')
    channels={0:1,2:3,4:2,6:4}[header['color_type']]
    expected=(header['width']*channels+1)*header['height']
    if expected>MAX_IMAGE_PIXELS*4+header['height']:raise ValueError('PNG decoded image limit exceeded')
    try:
        decoder=zlib.decompressobj();raw=decoder.decompress(bytes(compressed),expected+1)
        if len(raw)>expected or decoder.unconsumed_tail:raise ValueError('PNG decoded data exceeds the declared dimensions')
        raw+=decoder.flush(expected-len(raw)+1)
    except zlib.error as exc:raise ValueError('Invalid PNG compressed image data') from exc
    if len(raw)!=expected or not decoder.eof or decoder.unused_data:raise ValueError('PNG scanline size is invalid')
    stride=header['width']*channels
    if any(raw[row*(stride+1)]>4 for row in range(header['height'])):raise ValueError('Unsupported PNG scanline filter')
    return header

def lease_token(item:DistributedWorkItem,device:Device)->str:
    if not item.lease_id or not device.credential_hash: return ''
    material=f'{item.id}:{device.id}:{item.lease_id}:{item.attempt_count}'.encode()
    return hmac.new(secret().encode(),material,hashlib.sha256).hexdigest()

def valid_lease(item:DistributedWorkItem,device:Device,presented:str)->bool:
    return bool(item.assigned_device_id==device.id and item.lease_expires_at and item.lease_expires_at.replace(tzinfo=utcnow().tzinfo)>utcnow() and hmac.compare_digest(lease_token(item,device),presented))

def event(db:Session,workload_id:str,event_type:str,*,item:DistributedWorkItem|None=None,device:Device|None=None,actor_id:str|None=None,details:dict|None=None)->None:
    db.add(WorkloadEvent(workload_id=workload_id,work_item_id=item.id if item else None,device_id=device.id if device else None,actor_id=actor_id,event_type=event_type,details=details or {}))

def item_out(item:DistributedWorkItem,device:Device|None=None)->dict:
    return {'id':item.id,'workload_id':item.workload_id,'sequence':item.sequence,'status':item.status,
            'assigned_device_id':item.assigned_device_id,'assigned_user_id':item.assigned_user_id,
            'completed_units':item.completed_units,'total_units':item.total_units,'attempt_count':item.attempt_count,
            'lease_expires_at':item.lease_expires_at,'started_at':item.started_at,'completed_at':item.completed_at,
            'failure_reason':item.failure_reason,'output_manifest':item.output_manifest}

def refresh_workload(db:Session,workload:DistributedWorkload)->None:
    items=db.scalars(select(DistributedWorkItem).where(DistributedWorkItem.workload_id==workload.id)).all()
    if not items:return
    if all(i.status=='COMPLETED' for i in items):
        manifest=[]
        for item in sorted(items,key=lambda i:i.sequence):manifest.extend(item.output_manifest or [])
        workload.result_manifest=manifest;workload.status='COMPLETED';workload.completed_at=utcnow()
    elif any(i.status=='FAILED' for i in items) and all(i.status in {'COMPLETED','FAILED','CANCELLED'} for i in items):
        workload.status='FAILED';workload.completed_at=utcnow();workload.error_summary='One or more work batches exhausted their retry limit.'
    elif any(i.status in {'ASSIGNED','ACCEPTED','RUNNING'} for i in items):
        workload.status='RUNNING';workload.completed_at=None
    else:
        workload.status='QUEUED';workload.completed_at=None
    workload.updated_at=utcnow()

def recover_expired(db:Session,project_id:str|None=None)->int:
    query=select(DistributedWorkItem).where(DistributedWorkItem.status.in_(['ASSIGNED','ACCEPTED','RUNNING']),DistributedWorkItem.lease_expires_at<=utcnow())
    if project_id:
        query=query.join(DistributedWorkload,DistributedWorkload.id==DistributedWorkItem.workload_id).where(DistributedWorkload.project_id==project_id)
    items=db.scalars(query).all();affected=set()
    for item in items:
        workload=db.get(DistributedWorkload,item.workload_id);device=db.get(Device,item.assigned_device_id) if item.assigned_device_id else None
        old_device=item.assigned_device_id
        if item.attempt_count<MAX_ATTEMPTS and workload.status not in {'CANCELLED','COMPLETED'}:
            db.query(WorkloadArtifact).filter(WorkloadArtifact.work_item_id==item.id,WorkloadArtifact.direction=='OUTPUT').delete(synchronize_session=False)
            item.status='QUEUED';item.completed_units=0;item.output_manifest=[];item.failure_reason=None
            workload.retry_count+=1
            action='WORK_ITEM_REQUEUED'
        else:
            item.status='FAILED';item.failure_reason='Worker lease expired after the retry limit.';item.completed_at=utcnow();action='WORK_ITEM_FAILED'
        item.assigned_device_id=None;item.assigned_user_id=None;item.lease_id=None;item.lease_expires_at=None;item.updated_at=utcnow()
        event(db,workload.id,action,item=item,device=device,details={'previous_device_id':old_device,'attempt_count':item.attempt_count})
        affected.add(workload.id)
    for workload_id in affected:refresh_workload(db,db.get(DistributedWorkload,workload_id))
    if items:db.commit()
    return len(items)

def claim_next(db:Session,device:Device)->tuple[DistributedWorkItem,DistributedWorkload,str]|None:
    """Work-conserving pull scheduling: priority with age-based promotion, one lease per available local slot."""
    if device.connection_status!='CONNECTED' or device.last_seen_at.replace(tzinfo=utcnow().tzinfo)<utcnow()-WORKER_PROFILE_TTL:
        return None
    profile=db.get(WorkerProfile,device.id)
    if not profile or profile.reported_at.replace(tzinfo=utcnow().tzinfo)<utcnow()-WORKER_PROFILE_TTL or profile.max_concurrency<1 or 'image.resize.v1' not in (profile.handler_ids or []):
        return None
    # A write first serializes the capacity check in SQLite, preventing concurrent claims from exceeding a worker's slots.
    db.execute(update(WorkerProfile).where(WorkerProfile.device_id==device.id).values(reported_at=profile.reported_at))
    active=db.scalar(select(func.count()).select_from(DistributedWorkItem).where(DistributedWorkItem.assigned_device_id==device.id,DistributedWorkItem.status.in_(['ASSIGNED','ACCEPTED','RUNNING']))) or 0
    if active>=profile.max_concurrency:return None
    candidates=db.execute(select(DistributedWorkItem,DistributedWorkload).join(DistributedWorkload,DistributedWorkload.id==DistributedWorkItem.workload_id).where(DistributedWorkItem.status=='QUEUED',DistributedWorkload.status.in_(['QUEUED','RUNNING']),DistributedWorkload.handler_id=='image.resize.v1')).all()
    now=utcnow()
    candidates=sorted(candidates,key=lambda pair:(-(pair[1].priority+min(4,int((now-pair[1].created_at.replace(tzinfo=now.tzinfo)).total_seconds()//3600))),pair[1].created_at,pair[0].sequence))
    for item,workload in candidates:
        if workload.project_id!=device.project_id:continue
        if workload.options.get('eligible_device_ids') and device.id not in workload.options['eligible_device_ids']:continue
        active_for_workload=db.scalar(select(func.count()).select_from(DistributedWorkItem).where(DistributedWorkItem.workload_id==workload.id,DistributedWorkItem.status.in_(['ASSIGNED','ACCEPTED','RUNNING']))) or 0
        if active_for_workload>=workload.max_concurrency:continue
        result=db.execute(update(DistributedWorkItem).where(DistributedWorkItem.id==item.id,DistributedWorkItem.status=='QUEUED').values(status='ASSIGNED',assigned_device_id=device.id,assigned_user_id=device.user_id,lease_id=secrets.token_hex(16),lease_expires_at=now+timedelta(seconds=LEASE_SECONDS),attempt_count=item.attempt_count+1,assigned_at=now,updated_at=now))
        if result.rowcount!=1:continue
        db.flush();db.refresh(item);event(db,workload.id,'WORK_ITEM_ASSIGNED',item=item,device=device,details={'attempt_count':item.attempt_count,'priority':workload.priority});workload.status='RUNNING';workload.updated_at=now;db.commit();db.refresh(item)
        return item,workload,lease_token(item,device)
    db.rollback()
    return None

def assignment_payload(db:Session,item:DistributedWorkItem,workload:DistributedWorkload,device:Device)->dict:
    inputs=db.scalars(select(WorkloadArtifact).where(WorkloadArtifact.workload_id==workload.id,WorkloadArtifact.direction=='INPUT',WorkloadArtifact.id.in_(item.input_artifact_ids))).all()
    if len(inputs)!=len(item.input_artifact_ids):raise HTTPException(500,'Work item input inventory is incomplete')
    outputs=db.scalars(select(WorkloadArtifact).where(WorkloadArtifact.work_item_id==item.id,WorkloadArtifact.direction=='OUTPUT')).all()
    return {'id':item.id,'workload_id':workload.id,'title':workload.title,'handler_id':workload.handler_id,'status':item.status,
            'lease_token':lease_token(item,device),'lease_expires_at':item.lease_expires_at,'attempt_count':item.attempt_count,
            'sequence':item.sequence,'options':workload.options,'completed_units':max(item.completed_units,len(outputs)),
            'completed_input_ids':[r.source_artifact_id for r in outputs if r.source_artifact_id],
            'inputs':[{'id':r.id,'file_name':r.file_name,'sha256':r.sha256,'size_bytes':r.size_bytes} for r in inputs]}
