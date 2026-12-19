from typing import Literal
from pydantic import BaseModel, Field

class WorkloadCreateIn(BaseModel):
    title:str=Field(min_length=1,max_length=200)
    priority:int=Field(default=3,ge=1,le=5)
    batch_size:int=Field(default=10,ge=1,le=25)
    max_concurrency:int=Field(default=16,ge=1,le=64)
    max_width:int=Field(default=512,ge=1,le=4096)
    max_height:int=Field(default=512,ge=1,le=4096)
    eligible_device_ids:list[str]=Field(default_factory=list,max_length=64)

class WorkloadInputIn(BaseModel):
    file_name:str=Field(min_length=1,max_length=180,pattern=r'^[A-Za-z0-9][A-Za-z0-9._ -]*\.[pP][nN][gG]$')
    sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    content_base64:str=Field(min_length=76,max_length=7_000_000)

class WorkerCapacityIn(BaseModel):
    max_concurrency:int=Field(ge=0,le=4)
    cpu_cores:int=Field(ge=1,le=256)
    total_memory_bytes:int=Field(gt=0,le=2**63-1)
    available_memory_bytes:int=Field(ge=0,le=2**63-1)
    handler_ids:list[Literal['image.resize.v1']]=Field(default_factory=list,max_length=8)

class WorkItemLeaseIn(BaseModel):
    lease_token:str=Field(min_length=64,max_length=64,pattern=r'^[0-9a-f]{64}$')

class WorkItemProgressIn(WorkItemLeaseIn):
    completed_units:int=Field(ge=0,le=25)
    detail:str=Field(default='',max_length=300)

class WorkItemFailureIn(WorkItemLeaseIn):
    reason:str=Field(min_length=1,max_length=1000)

class WorkItemOutputIn(WorkItemLeaseIn):
    input_artifact_id:str
    sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    content_base64:str=Field(min_length=76,max_length=7_000_000)
    input_width:int=Field(ge=1,le=10000)
    input_height:int=Field(ge=1,le=10000)
    output_width:int=Field(ge=1,le=4096)
    output_height:int=Field(ge=1,le=4096)
    processing_ms:int=Field(ge=0,le=3600000)

class WorkloadCancelIn(BaseModel):
    reason:str=Field(default='Cancelled by host',max_length=300)

WorkloadStatus=Literal['UPLOADING','QUEUED','RUNNING','COMPLETED','FAILED','CANCELLED']
