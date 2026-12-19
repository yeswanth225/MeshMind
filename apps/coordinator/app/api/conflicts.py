from datetime import datetime, timezone
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel, Field
from pydantic import field_validator
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import (User, Project, Task, Device, AgentWorkspace, AgentEvent, ApiContract, Membership, FileOwnershipRule, ConflictRecord,
                      ConflictStatusChange, ValidationCheck, ValidationResult, utcnow)
from ..security import current_user
from ..services import membership, host
from ..api.agent import device_from_header
from ..conflict_engine import ConflictAnalyzer, ApiContractValidator, ValidationRunner, ACTIVE_WINDOW

router=APIRouter(prefix='/api/v1',tags=['conflicts and validation'])
DB=Annotated[Session,Depends(get_db)]; Current=Annotated[User,Depends(current_user)]

class OwnershipIn(BaseModel):
    pattern:str=Field(min_length=1,max_length=300)
    ownership_type:Literal['EXCLUSIVE','SHARED','RESTRICTED','HOST_CONTROLLED']
    owner_id:str|None=None

class StatusIn(BaseModel):
    status:Literal['OPEN','ACKNOWLEDGED','IN_PROGRESS','RESOLVED','IGNORED']

class CheckIn(BaseModel):
    identifier:str=Field(pattern=r'^[A-Za-z0-9_-]{1,100}$')
    check_type:Literal['LINT','FORMAT','TYPECHECK','UNIT_TEST','INTEGRATION_TEST','API_CONTRACT','DEPENDENCY','BUILD','GIT_DIFF']
    command_kind:Literal['npm_script','git_diff']
    script_name:str|None=None
    workspace_id:str
    device_id:str
    timeout_seconds:int=Field(default=60,ge=1,le=300)
    requires_approval:bool=False

class ResultIn(BaseModel):
    check_id:str
    task_id:str|None=None
    status:Literal['PASSED','FAILED','TIMED_OUT','CANCELLED','ERROR']
    started_at:datetime
    completed_at:datetime
    output_summary:str=Field(default='',max_length=4000)
    failure_summary:str=Field(default='',max_length=1000)
    execution_metadata:dict=Field(default_factory=dict)

class MergeCheckIn(BaseModel):
    workspace_id:str
    branch:str=Field(max_length=200)
    target_branch:str=Field(max_length=200)
    conflicted:bool
    summary:str=Field(max_length=1000)

class ManifestIn(BaseModel):
    workspace_id:str
    branch:str=Field(max_length=200)
    path:Literal['package.json']='package.json'
    dependencies:dict[str,str]=Field(default_factory=dict)

class InventoryEndpoint(BaseModel):
    path:str=Field(max_length=500,pattern=r'^/')
    method:Literal['GET','POST','PUT','PATCH','DELETE']
    request_schema:dict=Field(default_factory=dict)
    response_schema:dict=Field(default_factory=dict)
    authentication_required:bool|None=None
    status_codes:list[int]=Field(default_factory=list,max_length=20)

    @field_validator('request_schema','response_schema')
    @classmethod
    def valid_schema(cls,value:dict):
        try: Draft202012Validator.check_schema(value)
        except SchemaError as exc: raise ValueError('Invalid JSON Schema') from exc
        return value

class InventoryIn(BaseModel):
    workspace_id:str
    endpoints:list[InventoryEndpoint]=Field(max_length=200)

def metadata_event(db:Session,device:Device,workspace_id:str,event_type:str,metadata:dict):
    from uuid import uuid4
    workspace=db.scalar(select(AgentWorkspace).where(AgentWorkspace.device_id==device.id,AgentWorkspace.workspace_id==workspace_id))
    if not workspace or workspace.project_id!=device.project_id: raise HTTPException(403,'Workspace not registered')
    event=AgentEvent(event_id=str(uuid4()),event_type=event_type,project_id=device.project_id,device_id=device.id,user_id=device.user_id,timestamp=utcnow(),metadata_json=metadata)
    db.add(event);db.commit()
    return {'event_id':event.event_id}

@router.post('/agents/dependency-manifest',status_code=201)
def agent_manifest(body:ManifestIn,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization)
    if len(body.dependencies)>300 or any(len(k)>100 or len(v)>100 for k,v in body.dependencies.items()): raise HTTPException(422,'Manifest too large')
    return metadata_event(db,device,body.workspace_id,'dependency.manifest',body.model_dump())

@router.post('/agents/implementation-inventory',status_code=201)
def agent_inventory(body:InventoryIn,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization)
    # Store only path/method/schema summaries, with no source content.
    for endpoint in body.endpoints:
        if len(str(endpoint.model_dump()))>5000: raise HTTPException(422,'Endpoint schema too large')
    return metadata_event(db,device,body.workspace_id,'implementation.inventory',body.model_dump())

@router.get('/projects/{project_id}/contract-verification')
def contract_verification(project_id:str,user:Current,db:DB):
    membership(db,project_id,user.id)
    from datetime import timezone
    contracts=db.scalars(select(ApiContract).where(ApiContract.project_id==project_id,ApiContract.approval_status=='PUBLISHED')).all()
    events=db.scalars(select(AgentEvent).where(AgentEvent.project_id==project_id,AgentEvent.event_type=='implementation.inventory')).all()
    recent=[e for e in events if utcnow()-e.received_at.replace(tzinfo=timezone.utc)<=ACTIVE_WINDOW]
    return ApiContractValidator().evaluate(contracts,recent)

@router.post('/agents/merge-check',status_code=201)
def agent_merge_check(body:MergeCheckIn,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization)
    project=db.get(Project,device.project_id)
    if body.target_branch!=project.default_branch: raise HTTPException(422,'Target must be project default branch')
    return metadata_event(db,device,body.workspace_id,'git.merge-check',body.model_dump())

def conflict_data(row):
    return {key:getattr(row,key) for key in ('id','project_id','conflict_type','severity','title','description','affected_files','affected_tasks','involved_members','involved_devices','evidence','suggested_resolution','resolution_status','requires_human_approval','detected_at','resolved_at')}

@router.post('/projects/{project_id}/conflicts/analyze')
def analyze(project_id:str,user:Current,db:DB):
    host(db,project_id,user.id)
    project=db.get(Project,project_id)
    if not project: raise HTTPException(404,'Project not found')
    count=ConflictAnalyzer().run(db,project_id,project.default_branch)
    return {'findings':count}

@router.get('/projects/{project_id}/conflicts')
def list_conflicts(project_id:str,user:Current,db:DB,severity:str|None=None):
    membership(db,project_id,user.id)
    if severity and severity not in {'INFORMATION','WARNING','HIGH','CRITICAL'}: raise HTTPException(422,'Invalid severity')
    stmt=select(ConflictRecord).where(ConflictRecord.project_id==project_id)
    if severity: stmt=stmt.where(ConflictRecord.severity==severity)
    return [conflict_data(r) for r in db.scalars(stmt.order_by(ConflictRecord.detected_at.desc())).all()]

@router.get('/conflicts/{conflict_id}')
def conflict_detail(conflict_id:str,user:Current,db:DB):
    row=db.get(ConflictRecord,conflict_id)
    if not row: raise HTTPException(404,'Conflict not found')
    membership(db,row.project_id,user.id)
    data=conflict_data(row)
    data['history']=[{'old_status':h.old_status,'new_status':h.new_status,'actor_id':h.actor_id,'reason':h.reason,'changed_at':h.changed_at} for h in db.scalars(select(ConflictStatusChange).where(ConflictStatusChange.conflict_id==row.id).order_by(ConflictStatusChange.changed_at)).all()]
    return data

@router.patch('/conflicts/{conflict_id}/status')
def conflict_status(conflict_id:str,body:StatusIn,user:Current,db:DB):
    row=db.get(ConflictRecord,conflict_id)
    if not row: raise HTTPException(404,'Conflict not found')
    host(db,row.project_id,user.id)
    if row.resolution_status!=body.status:
        db.add(ConflictStatusChange(conflict_id=row.id,old_status=row.resolution_status,new_status=body.status,actor_id=user.id,reason='Status changed by project host.'))
        row.resolution_status=body.status
        row.resolved_at=utcnow() if body.status=='RESOLVED' else None
        db.commit()
    return conflict_data(row)

@router.post('/projects/{project_id}/ownership-rules',status_code=201)
def create_rule(project_id:str,body:OwnershipIn,user:Current,db:DB):
    host(db,project_id,user.id)
    if body.owner_id and not db.scalar(select(Membership).where(Membership.project_id==project_id,Membership.user_id==body.owner_id)):
        raise HTTPException(422,'Owner must be a project member')
    row=FileOwnershipRule(project_id=project_id,created_by=user.id,**body.model_dump());db.add(row);db.commit();db.refresh(row)
    return {'id':row.id,'pattern':row.pattern,'ownership_type':row.ownership_type,'owner_id':row.owner_id}

@router.get('/projects/{project_id}/ownership-rules')
def list_rules(project_id:str,user:Current,db:DB):
    membership(db,project_id,user.id)
    return [{'id':r.id,'pattern':r.pattern,'ownership_type':r.ownership_type,'owner_id':r.owner_id} for r in db.scalars(select(FileOwnershipRule).where(FileOwnershipRule.project_id==project_id)).all()]

@router.post('/projects/{project_id}/validation-checks',status_code=201)
def create_check(project_id:str,body:CheckIn,user:Current,db:DB):
    host(db,project_id,user.id)
    device=db.get(Device,body.device_id)
    workspace=db.scalar(select(AgentWorkspace).where(AgentWorkspace.device_id==body.device_id,AgentWorkspace.workspace_id==body.workspace_id,AgentWorkspace.project_id==project_id))
    if not device or device.project_id!=project_id or not workspace: raise HTTPException(422,'Registered workspace required')
    row=ValidationCheck(project_id=project_id,created_by=user.id,**body.model_dump())
    try: ValidationRunner.validate_check(row)
    except ValueError as exc: raise HTTPException(422,str(exc)) from exc
    db.add(row);db.commit();db.refresh(row)
    return check_data(row)

def check_data(r):
    return {key:getattr(r,key) for key in ('id','identifier','check_type','command_kind','script_name','workspace_id','device_id','timeout_seconds','requires_approval')}

@router.get('/projects/{project_id}/validation-checks')
def list_checks(project_id:str,user:Current,db:DB):
    membership(db,project_id,user.id)
    return [check_data(r) for r in db.scalars(select(ValidationCheck).where(ValidationCheck.project_id==project_id)).all()]

@router.get('/agents/validation-checks')
def agent_checks(authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization)
    return [check_data(r) for r in db.scalars(select(ValidationCheck).where(ValidationCheck.device_id==device.id)).all()]

@router.post('/agents/validation-results',status_code=201)
def agent_result(body:ResultIn,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization)
    check=db.get(ValidationCheck,body.check_id)
    if not check or check.device_id!=device.id or check.project_id!=device.project_id: raise HTTPException(403,'Check not authorized for device')
    if body.task_id:
        task=db.get(Task,body.task_id)
        if not task or task.project_id!=device.project_id: raise HTTPException(422,'Invalid task')
    if body.completed_at < body.started_at: raise HTTPException(422,'Invalid execution time')
    row=ValidationResult(project_id=device.project_id,device_id=device.id,task_id=body.task_id,
        check_type=check.check_type,command_identifier=check.identifier,status=body.status,
        started_at=body.started_at,completed_at=body.completed_at,output_summary=body.output_summary,
        failure_summary=body.failure_summary,execution_metadata={k:v for k,v in body.execution_metadata.items() if k in {'exit_code','duration_ms','workspace_id','script','timed_out'}})
    db.add(row);db.commit();db.refresh(row)
    return result_data(row)

def result_data(r):
    return {key:getattr(r,key) for key in ('id','project_id','task_id','device_id','check_type','status','command_identifier','started_at','completed_at','output_summary','failure_summary','execution_metadata')}

@router.get('/projects/{project_id}/validation-results')
def list_results(project_id:str,user:Current,db:DB,task_id:str|None=None):
    membership(db,project_id,user.id)
    stmt=select(ValidationResult).where(ValidationResult.project_id==project_id)
    if task_id: stmt=stmt.where(ValidationResult.task_id==task_id)
    return [result_data(r) for r in db.scalars(stmt.order_by(ValidationResult.started_at.desc()).limit(100)).all()]

@router.get('/validation-results/{result_id}')
def result_detail(result_id:str,user:Current,db:DB):
    row=db.get(ValidationResult,result_id)
    if not row: raise HTTPException(404,'Result not found')
    membership(db,row.project_id,user.id)
    return result_data(row)
