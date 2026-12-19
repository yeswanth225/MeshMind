import json
from datetime import timezone
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .models import ProjectContext, ApiContract, Task, utcnow
from .context_schemas import ContextIn, ContractIn, validate_json_schema

def record(db: Session, model, record_id: str, project_id: str):
    row = db.get(model, record_id)
    if row is None or row.project_id != project_id:
        raise HTTPException(404, 'Document version not found')
    return row

def history(db: Session, model, project_id: str, document_id: str):
    rows = db.scalars(select(model).where(model.project_id == project_id, model.document_id == document_id).order_by(model.version.desc())).all()
    if not rows: raise HTTPException(404, 'Document not found')
    return rows

def published_version(db: Session, model, project_id: str, document_id: str) -> int | None:
    return db.scalar(select(func.max(model.version)).where(model.project_id == project_id, model.document_id == document_id, model.approval_status == 'PUBLISHED'))

def output(db: Session, row) -> dict:
    latest = published_version(db, type(row), row.project_id, row.document_id)
    return {column.name: getattr(row, column.name) for column in row.__table__.columns} | {'is_outdated': latest is not None and row.version < latest}

def allowed_for_member(row, is_host: bool) -> bool:
    return is_host or row.approval_status in {'APPROVED','PUBLISHED'}

def visible_versions(db: Session, model, project_id: str, document_id: str, is_host: bool):
    rows = history(db, model, project_id, document_id)
    return rows if is_host else [row for row in rows if allowed_for_member(row, False)]

def create(db: Session, model, project_id: str, actor_id: str, body: ContextIn | ContractIn):
    row = model(project_id=project_id, created_by=actor_id, version=1, **body.model_dump())
    db.add(row); db.commit(); db.refresh(row)
    return row

def revise(db: Session, old, actor_id: str, changes: dict):
    model = type(old)
    latest = history(db, model, old.project_id, old.document_id)[0]
    if latest.id != old.id: raise HTTPException(409, 'Revise the latest version')
    values = {column.name: getattr(old, column.name) for column in old.__table__.columns if column.name not in {'id','version','created_by','approved_by','created_at','updated_at','approved_at','approval_status'}}
    values.update(changes)
    if model is ProjectContext and old.context_type == 'DATABASE_SCHEMA':
        try: parsed = json.loads(values['content'])
        except ValueError as exc: raise HTTPException(422, 'Invalid JSON Schema JSON') from exc
        if not isinstance(parsed, dict): raise HTTPException(422, 'Schema must be an object')
        validate_json_schema(parsed)
    row = model(**values, version=old.version+1, created_by=actor_id, approval_status='DRAFT')
    db.add(row); db.commit(); db.refresh(row)
    return row

def decide(db: Session, row, actor_id: str, decision: str):
    if decision in {'APPROVED','REJECTED'} and row.approval_status != 'DRAFT':
        raise HTTPException(409, 'Only a draft can be approved or rejected')
    if decision == 'PUBLISHED' and row.approval_status != 'APPROVED':
        raise HTTPException(409, 'Approve before publishing')
    if decision == 'PUBLISHED':
        latest = history(db, type(row), row.project_id, row.document_id)[0]
        if latest.id != row.id: raise HTTPException(409, 'Only the latest version can be published')
        if isinstance(row, ApiContract):
            conflicting = db.scalar(select(ApiContract).where(ApiContract.project_id == row.project_id, ApiContract.endpoint == row.endpoint, ApiContract.method == row.method, ApiContract.approval_status == 'PUBLISHED', ApiContract.document_id != row.document_id))
            if conflicting: raise HTTPException(409, 'A published contract already owns this endpoint and method')
    row.approval_status = decision
    row.approved_by = actor_id
    row.approved_at = utcnow()
    row.updated_at = utcnow()
    db.commit(); db.refresh(row)
    return row

def compare(first, second) -> dict:
    if first.document_id != second.document_id: raise HTTPException(409, 'Versions belong to different documents')
    ignored = {'id','version','created_by','approved_by','created_at','updated_at','approved_at','approval_status'}
    fields = [column.name for column in first.__table__.columns if column.name not in ignored]
    return {'from_version': first.version, 'to_version': second.version, 'changed_fields': {name: {'from': getattr(first,name), 'to':getattr(second,name)} for name in fields if getattr(first,name) != getattr(second,name)}}

def impact(db: Session, row) -> dict:
    tasks = db.scalars(select(Task).where(Task.project_id == row.project_id)).all()
    modules = set(row.affected_modules)
    affected = set(row.affected_task_ids)
    affected.update(task.id for task in tasks if task.target_module in modules)
    return {'affected_modules': row.affected_modules, 'affected_task_ids': sorted(affected)}
