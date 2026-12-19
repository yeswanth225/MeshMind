from typing import Annotated
from datetime import timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User, PromptSnapshot, utcnow
from ..security import current_user
from ..task_service import task_for_member
from .. import prompt_service as ps
from ..prompt_schemas import GenerateRequest, SaveRequest, PromptOut, PromptPreview

router = APIRouter(prefix='/api/v1/tasks/{task_id}')
DB = Annotated[Session, Depends(get_db)]
Current = Annotated[User, Depends(current_user)]

def require_assignee_or_host(db, task, user):
    from ..services import membership
    role = membership(db,task.project_id,user.id).role
    if role != 'HOST' and task.assigned_user_id != user.id:
        raise HTTPException(403, 'Only the host or assigned member can generate a prompt')

def prepare(db, task, user, body):
    payload,warnings,contexts,contracts,fingerprint = ps.assemble(db,task,user,body.context_document_ids)
    return payload,warnings,contexts,contracts,fingerprint

@router.post('/prompt/preview', response_model=PromptPreview)
def preview(task_id: str, body: GenerateRequest, user: Current, db: DB):
    task = task_for_member(db,task_id,user.id)
    require_assignee_or_host(db,task,user)
    payload,warnings,contexts,contracts,fingerprint = prepare(db,task,user,body)
    previous = ps.latest_snapshot(db,task.id)
    generated_at = previous.created_at.replace(tzinfo=timezone.utc) if previous and previous.input_hash == fingerprint and not body.regenerate else utcnow()
    return PromptPreview(task_id=task.id,project_id=task.project_id,content=ps.render(payload,warnings,contexts,contracts,generated_at),input_hash=fingerprint,context_versions=contexts,contract_versions=contracts,warnings=warnings,generated_at=generated_at)

@router.post('/generate-prompt', response_model=PromptOut)
def generate(task_id: str, body: GenerateRequest, user: Current, db: DB):
    task = task_for_member(db,task_id,user.id)
    require_assignee_or_host(db,task,user)
    payload,warnings,contexts,contracts,fingerprint = prepare(db,task,user,body)
    previous = ps.latest_snapshot(db,task.id)
    if previous and previous.input_hash == fingerprint and not previous.edited and not body.regenerate:
        return previous
    now = utcnow()
    row = PromptSnapshot(task_id=task.id,project_id=task.project_id,version=(previous.version+1 if previous else 1),content=ps.render(payload,warnings,contexts,contracts,now),input_hash=fingerprint,context_versions=contexts,contract_versions=contracts,warnings=warnings,created_by=user.id,created_at=now)
    db.add(row); db.commit(); db.refresh(row)
    return row

@router.get('/prompt', response_model=PromptOut)
def current_prompt(task_id: str, user: Current, db: DB):
    task = task_for_member(db,task_id,user.id)
    require_assignee_or_host(db,task,user)
    row = ps.latest_snapshot(db,task.id)
    if row is None: raise HTTPException(404, 'No saved prompt')
    return row

@router.get('/prompt/history', response_model=list[PromptOut])
def history(task_id: str, user: Current, db: DB):
    task = task_for_member(db,task_id,user.id)
    require_assignee_or_host(db,task,user)
    return db.scalars(select(PromptSnapshot).where(PromptSnapshot.task_id == task.id).order_by(PromptSnapshot.version.desc())).all()

@router.get('/prompt/history/{snapshot_id}', response_model=PromptOut)
def snapshot(task_id: str, snapshot_id: str, user: Current, db: DB):
    task = task_for_member(db,task_id,user.id)
    require_assignee_or_host(db,task,user)
    row = db.get(PromptSnapshot,snapshot_id)
    if row is None or row.task_id != task.id: raise HTTPException(404, 'Prompt snapshot not found')
    return row

@router.post('/prompt/save', response_model=PromptOut, status_code=201)
def save_edit(task_id: str, body: SaveRequest, user: Current, db: DB):
    task = task_for_member(db,task_id,user.id)
    require_assignee_or_host(db,task,user)
    source = db.get(PromptSnapshot,body.source_snapshot_id)
    latest = ps.latest_snapshot(db,task.id)
    if source is None or source.task_id != task.id or latest.id != source.id:
        raise HTTPException(409, 'Edit the latest saved prompt')
    # Editing may remove restrictions; keep the source metadata and require explicit user save.
    row = PromptSnapshot(task_id=task.id,project_id=task.project_id,version=latest.version+1,content=ps.safe_text(body.content),input_hash=source.input_hash,context_versions=source.context_versions,contract_versions=source.contract_versions,warnings=source.warnings,created_by=user.id,edited=True)
    db.add(row); db.commit(); db.refresh(row)
    return row
