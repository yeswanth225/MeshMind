import re
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import Task, TaskDependency, TaskActivity, Membership, Device, utcnow
from . import services

TRANSITIONS = {
    'BACKLOG': {'READY','BLOCKED'},
    'READY': {'BACKLOG','ASSIGNED','PENDING_ACCEPTANCE','BLOCKED'},
    'ASSIGNED': {'READY','PENDING_ACCEPTANCE','BLOCKED','CANCELLED'},
    'PENDING_ACCEPTANCE': {'ACCEPTED','REJECTED','READY','CANCELLED','FAILED'},
    'ACCEPTED': {'IN_PROGRESS','READY','CANCELLED','FAILED'},
    'IN_PROGRESS': {'BLOCKED','SUBMITTED_FOR_REVIEW','IN_REVIEW','FAILED','CANCELLED'},
    'BLOCKED': {'READY','ASSIGNED','PENDING_ACCEPTANCE','ACCEPTED','IN_PROGRESS','CANCELLED'},
    'SUBMITTED_FOR_REVIEW': {'APPROVED','IN_PROGRESS','FAILED','CANCELLED'},
    'APPROVED': {'COMPLETED','IN_PROGRESS'},
    'IN_REVIEW': {'VALIDATION_FAILED','APPROVED','COMPLETED','IN_PROGRESS'},
    'VALIDATION_FAILED': {'IN_PROGRESS','IN_REVIEW'},
    'FAILED': {'READY','ASSIGNED','PENDING_ACCEPTANCE','CANCELLED'},
    'REJECTED': {'READY','ASSIGNED','PENDING_ACCEPTANCE','CANCELLED'},
    'CANCELLED': set(),
    'COMPLETED': set(),
}

def task_for_member(db: Session, task_id: str, user_id: str) -> Task:
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(404, 'Task not found')
    services.own_or_host(db, task.project_id, user_id, task.assigned_user_id)
    return task

def blocked_by(db: Session, task: Task) -> list[str]:
    dependencies = db.scalars(select(TaskDependency).where(TaskDependency.task_id == task.id, TaskDependency.dependency_type == 'REQUIRED')).all()
    return [d.depends_on_id for d in dependencies if db.get(Task, d.depends_on_id).status != 'COMPLETED']

def output(db: Session, task: Task) -> dict:
    return {column.name: getattr(task, column.name) for column in Task.__table__.columns} | {'blocked_by': blocked_by(db, task)}

def activity(db: Session, task: Task, actor_id: str, action: str, details: dict) -> None:
    db.add(TaskActivity(task_id=task.id, actor_id=actor_id, action=action, details=details))
    task.updated_at = utcnow()

def transition(db: Session, task: Task, actor_id: str, status: str) -> None:
    if status == task.status:
        return
    if status not in TRANSITIONS[task.status]:
        raise HTTPException(409, f'Invalid transition: {task.status} to {status}')
    if status in {'READY','ASSIGNED','IN_PROGRESS','IN_REVIEW','COMPLETED'} and blocked_by(db, task):
        raise HTTPException(409, 'Required dependencies are incomplete')
    if status in {'ASSIGNED','PENDING_ACCEPTANCE','ACCEPTED','IN_PROGRESS','SUBMITTED_FOR_REVIEW','APPROVED'} and not task.assigned_user_id:
        raise HTTPException(409, 'Assign a project member first')
    previous = task.status
    task.status = status
    if status == 'PENDING_ACCEPTANCE':
        from datetime import timedelta
        task.lease_expires_at=utcnow()+timedelta(hours=24)
        task.progress=0
        task.accepted_at=None
        task.failure_reason=None
    if status == 'ACCEPTED':
        task.accepted_at=utcnow()
        task.lease_expires_at=None
    if status in {'FAILED','REJECTED','CANCELLED','COMPLETED'}:
        task.lease_expires_at=None
    if status=='COMPLETED': task.progress=100
    activity(db, task, actor_id, 'STATUS_CHANGED', {'from': previous, 'to': status})

def recalculate(db: Session, task: Task, actor_id: str) -> None:
    blocked = blocked_by(db, task)
    if blocked and task.status in {'READY','ASSIGNED'}:
        previous = task.status
        task.status = 'BLOCKED'
        activity(db, task, actor_id, 'AUTO_BLOCKED', {'from': previous, 'dependencies': blocked})
    elif not blocked and task.status == 'BLOCKED':
        task.status = 'ASSIGNED' if task.assigned_user_id else 'READY'
        activity(db, task, actor_id, 'AUTO_READY', {'to': task.status})

def recalculate_dependents(db: Session, task: Task, actor_id: str) -> None:
    for edge in db.scalars(select(TaskDependency).where(TaskDependency.depends_on_id == task.id)).all():
        recalculate(db, db.get(Task, edge.task_id), actor_id)

def add_dependency(db: Session, task: Task, target: Task, kind: str, actor_id: str) -> None:
    if task.project_id != target.project_id or task.id == target.id:
        raise HTTPException(409, 'Dependency must be another task in this project')
    if db.scalar(select(TaskDependency).where(TaskDependency.task_id == task.id, TaskDependency.depends_on_id == target.id)):
        raise HTTPException(409, 'Dependency already exists')
    stack, seen = [target.id], set()
    while stack:
        current = stack.pop()
        if current == task.id:
            raise HTTPException(409, 'Circular dependency')
        if current in seen: continue
        seen.add(current)
        stack.extend(db.scalars(select(TaskDependency.depends_on_id).where(TaskDependency.task_id == current)).all())
    db.add(TaskDependency(task_id=task.id, depends_on_id=target.id, dependency_type=kind))
    db.flush()
    activity(db, task, actor_id, 'DEPENDENCY_ADDED', {'depends_on_id': target.id, 'type': kind})
    recalculate(db, task, actor_id)

def branch_name(task: Task) -> str:
    slug = re.sub(r'[^a-z0-9]+', '-', task.title.lower()).strip('-')[:40] or 'work'
    return f'feature/task-{task.id[:8]}-{slug}'

def assign(db: Session, task: Task, user_id: str, device_id: str | None, actor_id: str) -> None:
    if not db.scalar(select(Membership).where(Membership.project_id == task.project_id, Membership.user_id == user_id)):
        raise HTTPException(422, 'Assignee is not a project member')
    if device_id:
        device = db.get(Device, device_id)
        if not device or device.project_id != task.project_id or device.user_id != user_id:
            raise HTTPException(422, 'Device does not belong to this member and project')
    task.assigned_user_id = user_id
    task.assigned_device_id = device_id
    if not task.branch_name:
        task.branch_name = branch_name(task)
    if task.status not in {'BACKLOG','READY','ASSIGNED','REJECTED','FAILED'}:
        raise HTTPException(409,'Task cannot be reassigned in its current state')
    if task.status=='BACKLOG': task.status='READY'
    if blocked_by(db,task): raise HTTPException(409,'Required dependencies are incomplete')
    previous=task.status
    transition(db,task,actor_id,'PENDING_ACCEPTANCE')
    activity(db, task, actor_id, 'ASSIGNED', {'user_id': user_id, 'device_id': device_id,'previous_status':previous})
