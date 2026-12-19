from typing import Annotated,Literal
import base64,hashlib
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel,Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User, Task, TaskDependency, TaskActivity, GitReport, Device, TaskArtifact, utcnow
from ..security import current_user
from .. import services, task_service as ts
from ..task_schemas import TaskCreate, TaskPatch, TaskOut, AssignIn, TransitionIn, DependencyIn, DependencyOut, ActivityOut, GitReportIn, GitReportOut

router = APIRouter(prefix='/api/v1')
DB = Annotated[Session, Depends(get_db)]
Current = Annotated[User, Depends(current_user)]

class ArtifactIn(BaseModel):
    file_name:str=Field(min_length=1,max_length=200,pattern=r'^[A-Za-z0-9][A-Za-z0-9._ -]*$')
    direction:Literal['INPUT','OUTPUT']
    sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    content_base64:str=Field(min_length=4,max_length=7_000_000)

def artifact_meta(row:TaskArtifact):
    return {k:getattr(row,k) for k in ('id','task_id','project_id','device_id','uploaded_by','direction','file_name','sha256','size_bytes','created_at')}

def verified_artifact(body:ArtifactIn)->bytes:
    try:data=base64.b64decode(body.content_base64,validate=True)
    except (ValueError,base64.binascii.Error):raise HTTPException(422,'Invalid base64 artifact')
    if len(data)>5*1024*1024:raise HTTPException(413,'Task artifacts are limited to 5 MiB each')
    if hashlib.sha256(data).hexdigest()!=body.sha256:raise HTTPException(422,'Artifact checksum mismatch')
    return data

@router.get('/tasks/{task_id}/artifacts')
def list_artifacts(task_id:str,user:Current,db:DB):
    ts.task_for_member(db,task_id,user.id)
    return [artifact_meta(r) for r in db.scalars(select(TaskArtifact).where(TaskArtifact.task_id==task_id).order_by(TaskArtifact.created_at)).all()]

@router.get('/tasks/{task_id}/artifacts/{artifact_id}')
def get_artifact(task_id:str,artifact_id:str,user:Current,db:DB):
    ts.task_for_member(db,task_id,user.id)
    row=db.scalar(select(TaskArtifact).where(TaskArtifact.id==artifact_id,TaskArtifact.task_id==task_id))
    if not row:raise HTTPException(404,'Artifact not found')
    return {**artifact_meta(row),'content_base64':base64.b64encode(row.content).decode('ascii')}

@router.post('/tasks/{task_id}/artifacts',status_code=201)
def upload_task_artifact(task_id:str,body:ArtifactIn,response:Response,user:Current,db:DB):
    task=ts.task_for_member(db,task_id,user.id);member=services.membership(db,task.project_id,user.id)
    if body.direction!='INPUT' or member.role!='HOST':raise HTTPException(403,'Only the host can provide task input artifacts')
    data=verified_artifact(body)
    existing=db.scalar(select(TaskArtifact).where(TaskArtifact.task_id==task.id,TaskArtifact.sha256==body.sha256,TaskArtifact.direction=='INPUT'))
    if existing:response.status_code=200;return artifact_meta(existing)
    row=TaskArtifact(task_id=task.id,project_id=task.project_id,uploaded_by=user.id,direction='INPUT',file_name=body.file_name,sha256=body.sha256,size_bytes=len(data),content=data)
    db.add(row);db.commit();db.refresh(row);return artifact_meta(row)

@router.post('/projects/{project_id}/tasks', response_model=TaskOut, status_code=201)
async def create_task(project_id: str, body: TaskCreate, user: Current, db: DB):
    services.host(db, project_id, user.id)
    task = Task(project_id=project_id, **body.model_dump())
    db.add(task); db.flush()
    ts.activity(db, task, user.id, 'CREATED', {})
    db.commit(); db.refresh(task)
    from .agent import hub
    await hub.broadcast(project_id, {'type':'task.updated','task_id':task.id})
    return ts.output(db, task)

@router.get('/projects/{project_id}/tasks', response_model=list[TaskOut])
def list_tasks(project_id: str, user: Current, db: DB, assigned_to_me: bool = False):
    member = services.membership(db, project_id, user.id)
    query = select(Task).where(Task.project_id == project_id).order_by(Task.created_at)
    if assigned_to_me or member.role != 'HOST': query = query.where(Task.assigned_user_id == user.id)
    return [ts.output(db, row) for row in db.scalars(query).all()]

@router.get('/tasks/{task_id}', response_model=TaskOut)
def task_detail(task_id: str, user: Current, db: DB):
    return ts.output(db, ts.task_for_member(db, task_id, user.id))

@router.patch('/tasks/{task_id}', response_model=TaskOut)
async def edit_task(task_id: str, body: TaskPatch, user: Current, db: DB):
    task = ts.task_for_member(db, task_id, user.id)
    services.host(db, task.project_id, user.id)
    changes = body.model_dump(exclude_unset=True)
    status = changes.pop('status', None)
    for key, value in changes.items(): setattr(task, key, value)
    if changes: ts.activity(db, task, user.id, 'EDITED', {'fields': list(changes)})
    if status: ts.transition(db, task, user.id, status)
    db.commit(); db.refresh(task)
    if status == 'COMPLETED':
        ts.recalculate_dependents(db, task, user.id); db.commit()
    from .agent import hub
    await hub.broadcast(task.project_id, {'type':'task.updated','task_id':task.id})
    return ts.output(db, task)

@router.post('/tasks/{task_id}/assign', response_model=TaskOut)
async def assign_task(task_id: str, body: AssignIn, user: Current, db: DB):
    task = ts.task_for_member(db, task_id, user.id)
    services.host(db, task.project_id, user.id)
    ts.assign(db, task, body.user_id, body.device_id, user.id)
    db.commit(); db.refresh(task)
    from .agent import hub
    await hub.broadcast(task.project_id, {'type':'task.updated','task_id':task.id})
    return ts.output(db, task)

@router.post('/tasks/{task_id}/status', response_model=TaskOut)
async def change_status(task_id: str, body: TransitionIn, user: Current, db: DB):
    task = ts.task_for_member(db, task_id, user.id)
    member = services.membership(db, task.project_id, user.id)
    if member.role != 'HOST' and task.assigned_user_id != user.id:
        raise HTTPException(403, 'Only host or assignee can change status')
    if member.role != 'HOST' and body.status not in {'IN_PROGRESS','IN_REVIEW','VALIDATION_FAILED'}:
        raise HTTPException(403, 'Use the authenticated agent task actions for acceptance, failure, or submission')
    if body.status == 'COMPLETED' and member.role != 'HOST':
        raise HTTPException(403, 'Host approval required to complete')
    ts.transition(db, task, user.id, body.status)
    if body.status == 'COMPLETED': ts.recalculate_dependents(db, task, user.id)
    db.commit(); db.refresh(task)
    from .agent import hub
    await hub.broadcast(task.project_id, {'type':'task.updated','task_id':task.id})
    return ts.output(db, task)

@router.post('/tasks/{task_id}/complete', response_model=TaskOut)
async def complete_task(task_id: str, user: Current, db: DB):
    task = ts.task_for_member(db, task_id, user.id)
    services.host(db, task.project_id, user.id)
    ts.transition(db, task, user.id, 'COMPLETED')
    ts.recalculate_dependents(db, task, user.id)
    db.commit(); db.refresh(task)
    from .agent import hub
    await hub.broadcast(task.project_id, {'type':'task.updated','task_id':task.id})
    return ts.output(db, task)

@router.get('/tasks/{task_id}/dependencies', response_model=list[DependencyOut])
def dependencies(task_id: str, user: Current, db: DB):
    ts.task_for_member(db, task_id, user.id)
    return db.scalars(select(TaskDependency).where(TaskDependency.task_id == task_id)).all()

@router.post('/tasks/{task_id}/dependencies', response_model=DependencyOut, status_code=201)
def add_dependency(task_id: str, body: DependencyIn, user: Current, db: DB):
    task = ts.task_for_member(db, task_id, user.id)
    services.host(db, task.project_id, user.id)
    target = db.get(Task, body.depends_on_id)
    if not target: raise HTTPException(404, 'Dependency task not found')
    ts.add_dependency(db, task, target, body.dependency_type, user.id)
    db.commit()
    return DependencyOut(task_id=task.id, depends_on_id=target.id, dependency_type=body.dependency_type)

@router.delete('/tasks/{task_id}/dependencies/{depends_on_id}', status_code=204)
def remove_dependency(task_id: str, depends_on_id: str, user: Current, db: DB):
    task = ts.task_for_member(db, task_id, user.id)
    services.host(db, task.project_id, user.id)
    edge = db.scalar(select(TaskDependency).where(TaskDependency.task_id == task_id, TaskDependency.depends_on_id == depends_on_id))
    if not edge: raise HTTPException(404, 'Dependency not found')
    db.delete(edge); db.flush()
    ts.activity(db, task, user.id, 'DEPENDENCY_REMOVED', {'depends_on_id': depends_on_id})
    ts.recalculate(db, task, user.id)
    db.commit()

@router.get('/tasks/{task_id}/activity', response_model=list[ActivityOut])
def activity(task_id: str, user: Current, db: DB):
    ts.task_for_member(db, task_id, user.id)
    return db.scalars(select(TaskActivity).where(TaskActivity.task_id == task_id).order_by(TaskActivity.created_at, TaskActivity.id)).all()

@router.post('/projects/{project_id}/git-reports', response_model=GitReportOut, status_code=201)
def post_git_report(project_id: str, body: GitReportIn, user: Current, db: DB):
    services.membership(db, project_id, user.id)
    device = db.get(Device, body.device_id)
    if not device or device.project_id != project_id or device.user_id != user.id:
        raise HTTPException(422, 'Device does not belong to this member and project')
    data = body.model_dump(mode='json')
    data['collected_at'] = body.collected_at
    report = GitReport(project_id=project_id, user_id=user.id, **data)
    db.add(report); db.commit(); db.refresh(report)
    return report

@router.get('/projects/{project_id}/git-reports', response_model=list[GitReportOut])
def git_reports(project_id: str, user: Current, db: DB):
    member=services.membership(db, project_id, user.id)
    query=select(GitReport).where(GitReport.project_id == project_id)
    if member.role!='HOST':query=query.where(GitReport.user_id==user.id)
    return db.scalars(query.order_by(GitReport.received_at.desc()).limit(100)).all()
