from datetime import timedelta, timezone
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import (User, Project, Task, Device, AgentWorkspace, GitReport, CodeReview, ReviewComment,
    IntegrationAuthorization, IntegrationRecord, ConflictRecord, ValidationResult, utcnow)
from ..security import current_user
from ..services import membership, host, own_or_host
from ..api.agent import device_from_header

router=APIRouter(prefix='/api/v1',tags=['code reviews'])
DB=Annotated[Session,Depends(get_db)]; Current=Annotated[User,Depends(current_user)]

class SubmitIn(BaseModel):
    task_id:str
    workspace_id:str
    branch:str=Field(max_length=200)
    head_sha:str=Field(pattern=r'^[0-9a-f]{40}$')
    changed_files:list[str]=Field(max_length=500)
    commits:list[dict]=Field(max_length=30)

class CommentIn(BaseModel):
    body:str=Field(min_length=1,max_length=5000)
    file_path:str|None=Field(default=None,max_length=500)

class DecisionIn(BaseModel):
    decision:Literal['APPROVED','CHANGES_REQUESTED']

class CompleteIn(BaseModel):
    source_sha:str=Field(pattern=r'^[0-9a-f]{40}$')
    target_before_sha:str=Field(pattern=r'^[0-9a-f]{40}$')
    target_after_sha:str=Field(pattern=r'^[0-9a-f]{40}$')

def review_data(db:Session,r:CodeReview):
    comments=db.scalars(select(ReviewComment).where(ReviewComment.review_id==r.id).order_by(ReviewComment.created_at)).all()
    validations=db.scalars(select(ValidationResult).where(ValidationResult.task_id==r.task_id).order_by(ValidationResult.started_at.desc()).limit(20)).all()
    conflicts=db.scalars(select(ConflictRecord).where(ConflictRecord.project_id==r.project_id,ConflictRecord.resolution_status.in_(['OPEN','ACKNOWLEDGED','IN_PROGRESS']))).all()
    return {'id':r.id,'project_id':r.project_id,'task_id':r.task_id,'author_id':r.author_id,'reviewer_id':r.reviewer_id,
        'device_id':r.device_id,'branch':r.branch,'target_branch':r.target_branch,'head_sha':r.head_sha,
        'changed_files':r.changed_files,'commits':r.commits,'status':r.status,'submitted_at':r.submitted_at,'reviewed_at':r.reviewed_at,
        'comments':[{'id':c.id,'author_id':c.author_id,'body':c.body,'file_path':c.file_path,'created_at':c.created_at} for c in comments],
        'validations':[{'id':v.id,'check_type':v.check_type,'status':v.status,'command_identifier':v.command_identifier,'completed_at':v.completed_at} for v in validations],
        'conflicts':[{'id':c.id,'severity':c.severity,'title':c.title,'resolution_status':c.resolution_status} for c in conflicts if r.task_id in (c.affected_tasks or []) or bool(set(r.changed_files)&set(c.affected_files or []))]}

@router.post('/agents/reviews/submit',status_code=201)
def submit(body:SubmitIn,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization)
    task=db.get(Task,body.task_id)
    workspace=db.scalar(select(AgentWorkspace).where(AgentWorkspace.device_id==device.id,AgentWorkspace.workspace_id==body.workspace_id))
    project=db.get(Project,device.project_id)
    if not task or task.project_id!=device.project_id or task.assigned_user_id!=device.user_id or not workspace or workspace.project_id!=device.project_id:
        raise HTTPException(403,'Task or workspace not assigned to device owner')
    if task.status!='IN_PROGRESS': raise HTTPException(409,'Task must be in progress before review submission')
    if body.branch==project.default_branch or (task.branch_name and task.branch_name!=body.branch): raise HTTPException(422,'Task branch mismatch')
    if any(not p or p.startswith(('/','\\')) or '..' in p.replace('\\','/').split('/') for p in body.changed_files): raise HTTPException(422,'Invalid changed file')
    report=db.scalar(select(GitReport).where(GitReport.device_id==device.id,GitReport.project_id==project.id,GitReport.branch==body.branch).order_by(GitReport.received_at.desc()))
    if not report: raise HTTPException(409,'Recent agent Git report required')
    existing=db.scalar(select(CodeReview).where(CodeReview.task_id==task.id,CodeReview.status.in_(['IN_REVIEW','APPROVED'])).order_by(CodeReview.submitted_at.desc()))
    if existing: raise HTTPException(409,'An active review already exists')
    row=CodeReview(project_id=project.id,task_id=task.id,author_id=device.user_id,device_id=device.id,
        branch=body.branch,target_branch=project.default_branch,head_sha=body.head_sha,
        changed_files=body.changed_files,commits=body.commits,git_report_id=report.id)
    db.add(row)
    from .. import task_service as ts
    ts.transition(db,task,device.user_id,'SUBMITTED_FOR_REVIEW')
    ts.activity(db,task,device.user_id,'REVIEW_SUBMITTED',{'review_id':row.id,'branch':row.branch,'head_sha':row.head_sha})
    db.commit();db.refresh(row)
    return review_data(db,row)

@router.get('/projects/{project_id}/reviews')
def reviews(project_id:str,user:Current,db:DB):
    member=membership(db,project_id,user.id)
    query=select(CodeReview).where(CodeReview.project_id==project_id)
    if member.role!='HOST':query=query.where(CodeReview.author_id==user.id)
    return [review_data(db,r) for r in db.scalars(query.order_by(CodeReview.submitted_at.desc()).limit(100)).all()]

@router.get('/reviews/{review_id}')
def review_detail(review_id:str,user:Current,db:DB):
    row=db.get(CodeReview,review_id)
    if not row: raise HTTPException(404,'Review not found')
    own_or_host(db,row.project_id,user.id,row.author_id)
    return review_data(db,row)

@router.post('/reviews/{review_id}/comments',status_code=201)
def comment(review_id:str,body:CommentIn,user:Current,db:DB):
    row=db.get(CodeReview,review_id)
    if not row: raise HTTPException(404,'Review not found')
    own_or_host(db,row.project_id,user.id,row.author_id)
    if body.file_path and body.file_path not in row.changed_files: raise HTTPException(422,'File is not in review')
    item=ReviewComment(review_id=row.id,author_id=user.id,body=body.body,file_path=body.file_path)
    db.add(item);db.commit()
    return {'id':item.id,'author_id':user.id,'body':item.body,'file_path':item.file_path,'created_at':item.created_at}

@router.post('/reviews/{review_id}/decision')
def decide(review_id:str,body:DecisionIn,user:Current,db:DB):
    row=db.get(CodeReview,review_id)
    if not row: raise HTTPException(404,'Review not found')
    host(db,row.project_id,user.id)
    if row.author_id==user.id: raise HTTPException(403,'Author cannot approve own review')
    if row.status!='IN_REVIEW': raise HTTPException(409,'Review is not awaiting decision')
    row.status=body.decision;row.reviewer_id=user.id;row.reviewed_at=utcnow()
    task=db.get(Task,row.task_id)
    if task.status not in {'SUBMITTED_FOR_REVIEW','IN_REVIEW'}: raise HTTPException(409,'Task is not awaiting review')
    from .. import task_service as ts
    ts.transition(db,task,user.id,'APPROVED' if body.decision=='APPROVED' else 'IN_PROGRESS')
    ts.activity(db,task,user.id,'REVIEW_DECISION',{'decision':body.decision,'review_id':row.id})
    db.commit();return review_data(db,row)

@router.post('/reviews/{review_id}/authorize-integration',status_code=201)
def authorize(review_id:str,user:Current,db:DB):
    row=db.get(CodeReview,review_id)
    if not row: raise HTTPException(404,'Review not found')
    host(db,row.project_id,user.id)
    if row.status!='APPROVED': raise HTTPException(409,'Approved review required')
    if db.scalar(select(IntegrationAuthorization).where(IntegrationAuthorization.review_id==row.id,IntegrationAuthorization.head_sha==row.head_sha)):
        raise HTTPException(409,'Authorization already issued for this head')
    record=IntegrationAuthorization(review_id=row.id,project_id=row.project_id,host_id=user.id,device_id=row.device_id,
        head_sha=row.head_sha,target_branch=row.target_branch,expires_at=utcnow()+timedelta(minutes=15))
    db.add(record);db.commit();db.refresh(record)
    return {'id':record.id,'review_id':row.id,'head_sha':row.head_sha,'target_branch':row.target_branch,'expires_at':record.expires_at}

@router.get('/agents/integration-authorizations/{authorization_id}')
def agent_authorization(authorization_id:str,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization)
    row=db.get(IntegrationAuthorization,authorization_id)
    if not row or row.device_id!=device.id or row.project_id!=device.project_id: raise HTTPException(404,'Authorization not found')
    review=db.get(CodeReview,row.review_id)
    if row.used_at or row.expires_at.replace(tzinfo=timezone.utc)<utcnow() or review.status!='APPROVED': raise HTTPException(409,'Authorization expired or no longer valid')
    return {'id':row.id,'review_id':review.id,'branch':review.branch,'head_sha':row.head_sha,'target_branch':row.target_branch,'task_id':review.task_id}

@router.post('/agents/integration-authorizations/{authorization_id}/complete',status_code=201)
def agent_complete(authorization_id:str,body:CompleteIn,authorization:Annotated[str|None,Header()]=None,db:Session=Depends(get_db)):
    device=device_from_header(db,authorization)
    row=db.get(IntegrationAuthorization,authorization_id)
    if not row or row.device_id!=device.id or row.project_id!=device.project_id: raise HTTPException(404,'Authorization not found')
    if row.used_at or row.expires_at.replace(tzinfo=timezone.utc)<utcnow(): raise HTTPException(409,'Authorization expired or used')
    if body.source_sha!=row.head_sha or body.target_after_sha!=row.head_sha: raise HTTPException(422,'Integrated head mismatch')
    review=db.get(CodeReview,row.review_id)
    if review.status!='APPROVED': raise HTTPException(409,'Review no longer approved')
    task=db.get(Task,review.task_id)
    if not task or task.status!='APPROVED': raise HTTPException(409,'Task approval required before Git integration completion')
    record=IntegrationRecord(authorization_id=row.id,review_id=review.id,project_id=row.project_id,device_id=device.id,
        source_sha=body.source_sha,target_before_sha=body.target_before_sha,target_after_sha=body.target_after_sha)
    db.add(record);row.used_at=utcnow();review.status='INTEGRATED'
    from .. import task_service as ts
    ts.transition(db,task,device.user_id,'COMPLETED')
    ts.activity(db,task,device.user_id,'GIT_INTEGRATED',{'review_id':review.id,'integration_authorization_id':row.id,'source_sha':body.source_sha,'target_before_sha':body.target_before_sha,'target_after_sha':body.target_after_sha})
    ts.recalculate_dependents(db,task,device.user_id)
    db.commit();db.refresh(record)
    return {'id':record.id,'review_id':review.id,'source_sha':record.source_sha,'target_before_sha':record.target_before_sha,'target_after_sha':record.target_after_sha,'completed_at':record.completed_at}

@router.get('/projects/{project_id}/integrations')
def integrations(project_id:str,user:Current,db:DB):
    host(db,project_id,user.id)
    rows=db.scalars(select(IntegrationRecord).where(IntegrationRecord.project_id==project_id).order_by(IntegrationRecord.completed_at.desc())).all()
    return [{'id':r.id,'review_id':r.review_id,'source_sha':r.source_sha,'target_before_sha':r.target_before_sha,'target_after_sha':r.target_after_sha,'completed_at':r.completed_at} for r in rows]
