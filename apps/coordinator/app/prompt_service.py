"""Task-aware prompt assembly from approved, versioned coordinator data."""
import hashlib
import json
import re
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import Project, Task, TaskDependency, ProjectContext, ApiContract, Membership, User, GitReport, PromptSnapshot
from .task_service import blocked_by

GLOBAL_TYPES = {'PROJECT_OVERVIEW','ARCHITECTURE','CODING_STANDARDS','FOLDER_STRUCTURE','DEVELOPMENT_WORKFLOW','SECURITY_RULES','TESTING_RULES','REQUIREMENTS','MODULE_BOUNDARIES','DATABASE_SCHEMA'}
SECRET_LINE = re.compile(r'(?im)^.*(?:password|secret|api[_-]?key|access[_-]?token|private[_-]?key)["\x27]?\s*[:=]\s*\S+.*$|^.*authorization\s*:\s*bearer\s+\S+.*$')
TOKEN_VALUE = re.compile(r'(?i)\b(?:sk-[A-Za-z0-9_-]{12,}|ghp_[A-Za-z0-9]{20,}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)\b')

def safe_text(value: object) -> str:
    text = str(value or '')
    return TOKEN_VALUE.sub('[REDACTED]', SECRET_LINE.sub('[REDACTED SENSITIVE LINE]', text))

def approved_latest(db: Session, model, project_id: str):
    rows = db.scalars(select(model).where(model.project_id == project_id).order_by(model.document_id, model.version.desc())).all()
    result, unpublished = {}, set()
    for row in rows:
        if row.approval_status == 'PUBLISHED' and row.document_id not in result:
            result[row.document_id] = row
        elif row.approval_status in {'DRAFT','APPROVED'}:
            unpublished.add(row.document_id)
    return list(result.values()), unpublished

def relevance(row, task: Task) -> bool:
    return task.id in row.affected_task_ids or bool(task.target_module and task.target_module in row.affected_modules)

def resolve_context(db: Session, task: Task, selected_ids: list[str] | None):
    rows, pending = approved_latest(db, ProjectContext, task.project_id)
    selected = set(selected_ids or [])
    relevant = [r for r in rows if relevance(r,task) or (r.context_type in GLOBAL_TYPES and not r.affected_modules and not r.affected_task_ids)]
    if selected_ids is not None:
        relevant = [r for r in relevant if r.document_id in selected or r.id in selected]
    relevant.sort(key=lambda r:(r.context_type,r.title,r.document_id))
    warnings = [f'No published {kind} context available' for kind in ('ARCHITECTURE','CODING_STANDARDS') if not any(r.context_type == kind for r in relevant)]
    warnings += [f'Newer unapproved proposal exists for {r.title}' for r in relevant if r.document_id in pending]
    return relevant, warnings

def resolve_contracts(db: Session, task: Task):
    rows, pending = approved_latest(db, ApiContract, task.project_id)
    relevant = [r for r in rows if relevance(r,task)]
    relevant.sort(key=lambda r:(r.name,r.endpoint,r.method,r.document_id))
    warnings = [f'Newer unapproved contract proposal exists for {r.name}' for r in relevant if r.document_id in pending]
    return relevant, warnings

def resolve_dependencies(db: Session, task: Task):
    edges = db.scalars(select(TaskDependency).where(TaskDependency.task_id == task.id)).all()
    rows = [(edge,db.get(Task,edge.depends_on_id)) for edge in edges]
    return sorted(rows,key=lambda x:x[1].title)

def resolve_ownership(db: Session, task: Task):
    rows = db.scalars(select(Task).where(Task.project_id == task.project_id, Task.id != task.id, Task.assigned_user_id.is_not(None), Task.status != 'COMPLETED')).all()
    owners = []
    for row in rows:
        overlap = sorted(set(task.allowed_files) & set(row.allowed_files))
        module = bool(task.target_module and task.target_module == row.target_module)
        if overlap or module:
            user = db.get(User,row.assigned_user_id)
            owners.append({'task_id':row.id,'user':user.email if user else row.assigned_user_id,'module':row.target_module,'overlapping_files':overlap})
    return sorted(owners,key=lambda x:x['task_id'])

def implementation_info(db: Session, task: Task):
    reports = db.scalars(select(GitReport).where(GitReport.project_id == task.project_id).order_by(GitReport.received_at.desc()).limit(30)).all()
    relevant = [r for r in reports if r.branch == task.branch_name or (task.target_module and any(task.target_module in p for p in r.changed_files))]
    return [{'branch':r.branch,'changed_files':r.changed_files[:30],'commits':[{'sha':c.get('sha'),'subject':c.get('subject')} for c in r.commits[:10]]} for r in relevant[:5]]

def assemble(db: Session, task: Task, user: User, selected_ids: list[str] | None):
    project = db.get(Project,task.project_id)
    member = db.scalar(select(Membership).where(Membership.project_id == task.project_id,Membership.user_id == user.id))
    contexts, cw = resolve_context(db,task,selected_ids)
    contracts, aw = resolve_contracts(db,task)
    deps = resolve_dependencies(db,task)
    payload = {
        'project':{'id':project.id,'name':project.name,'description':project.description,'technology_stack':project.technology_stack},
        'developer_role':member.role,
        'task':{key:getattr(task,key) for key in ('id','title','description','target_module','status','priority','branch_name','allowed_files','restricted_files','technologies','acceptance_criteria','expected_output','testing_requirements')},
        'contexts':[{'id':r.id,'document_id':r.document_id,'version':r.version,'type':r.context_type,'title':r.title,'content':r.content} for r in contexts],
        'contracts':[{'id':r.id,'document_id':r.document_id,'version':r.version,'name':r.name,'method':r.method,'endpoint':r.endpoint,'request_schema':r.request_schema,'response_schema':r.response_schema,'error_responses':r.error_responses,'authentication_required':r.authentication_required} for r in contracts],
        'dependencies':[{'id':d.id,'title':d.title,'status':d.status,'type':e.dependency_type} for e,d in deps],
        'ownership':resolve_ownership(db,task),
        'implementation':implementation_info(db,task),
    }
    warnings = cw+aw
    if blocked_by(db,task): warnings.append('Required task dependencies are incomplete')
    if not contexts: warnings.append('No relevant published project context available')
    if not contracts: warnings.append('No relevant published API contracts available')
    context_versions = [{'id':r.id,'document_id':r.document_id,'version':r.version} for r in contexts]
    contract_versions = [{'id':r.id,'document_id':r.document_id,'version':r.version} for r in contracts]
    serialized = json.dumps(payload,sort_keys=True,default=str,ensure_ascii=False)
    return payload, warnings, context_versions, contract_versions, hashlib.sha256(serialized.encode()).hexdigest()

def render(payload: dict, warnings: list[str], context_versions: list[dict], contract_versions: list[dict], generated_at: datetime) -> str:
    p = payload['project']; t = payload['task']
    def bullets(items): return '\n'.join('- '+safe_text(x) for x in items) if items else '- None specified'
    def json_block(value): return safe_text(json.dumps(value,indent=2,sort_keys=True,ensure_ascii=False))
    by_type: dict[str,list[dict]] = {}
    for row in payload['contexts']: by_type.setdefault(row['type'],[]).append(row)
    def docs(kind): return '\n\n'.join(f"### {safe_text(r['title'])} (v{r['version']})\n{safe_text(r['content'])}" for r in by_type.get(kind,[])) or 'No published relevant document available.'
    contract_text = '\n\n'.join(f"### {safe_text(r['name'])} v{r['version']} — {r['method']} {safe_text(r['endpoint'])}\nRequest JSON Schema: {json_block(r['request_schema'])}\nResponse JSON Schema: {json_block(r['response_schema'])}\nErrors: {json_block(r['error_responses'])}\nAuthentication required: {r['authentication_required']}" for r in payload['contracts']) or 'No relevant published contract available.'
    dependency_lines = [f"{d['title']} ({d['id']}) — {d['status']} [{d['type']}]" for d in payload['dependencies']]
    sections = [
        '# MeshMind task implementation prompt',
        f"## Project identity\n{safe_text(p['name'])} ({p['id']})\n{safe_text(p['description'])}",
        f"## Assigned developer role\n{payload['developer_role']}",
        f"## Implementation objective\n{safe_text(t['title'])} (task {t['id']})",
        f"## Task description\n{safe_text(t['description'])}\nTarget module: {safe_text(t['target_module'])}\nTask branch metadata: {safe_text(t['branch_name'])}",
        f"## Technologies\nProject: {safe_text(p['technology_stack'])}\nTask:\n{bullets(t['technologies'])}",
        f"## Approved architecture\n{docs('ARCHITECTURE')}",
        f"## Relevant API contracts\n{contract_text}",
        f"## Shared types and schemas\n{docs('DATABASE_SCHEMA')}",
        f"## Relevant folder structure\n{docs('FOLDER_STRUCTURE')}",
        f"## Allowed files\n{bullets(t['allowed_files'])}",
        f"## Restricted files\n{bullets(t['restricted_files'])}",
        f"## File ownership (inferred from active task assignments)\n{json_block(payload['ownership'])}",
        f"## Dependencies\n{bullets(dependency_lines)}",
        f"## Existing implementation information (Git metadata only)\n{json_block(payload['implementation'])}",
        f"## Coding rules\n{docs('CODING_STANDARDS')}\n{docs('SECURITY_RULES')}\n{docs('MODULE_BOUNDARIES')}",
        f"## Relevant project instructions\n{docs('PROJECT_OVERVIEW')}\n{docs('REQUIREMENTS')}\n{docs('DEVELOPMENT_WORKFLOW')}",
        f"## Acceptance criteria\n{bullets(t['acceptance_criteria'])}",
        f"## Testing instructions\n{docs('TESTING_RULES')}\nRequired tests:\n{bullets(t['testing_requirements'])}",
        f"## Expected deliverables\n{safe_text(t['expected_output']) or 'Implement the assigned task and its tests.'}",
        '## Final reporting instructions\nInspect the existing code before modifying files. Respect allowed and restricted file scopes. Do not expose credentials or environment secrets. Report changed files, tests run and actual results, unresolved issues, and any deviation from approved contracts. Do not claim unrun tests passed.',
        f"## Context warnings\n{bullets(warnings)}",
        f"## Prompt metadata\nTask ID: {t['id']}\nProject ID: {p['id']}\nContext version IDs: {json_block(context_versions)}\nContract version IDs: {json_block(contract_versions)}\nGenerated at: {generated_at.astimezone(timezone.utc).isoformat()}",
    ]
    return '\n\n'.join(sections)+'\n'

def latest_snapshot(db: Session, task_id: str):
    return db.scalar(select(PromptSnapshot).where(PromptSnapshot.task_id == task_id).order_by(PromptSnapshot.version.desc()))
