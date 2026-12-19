import json
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from jsonschema import Draft202012Validator
from ..database import get_db
from ..models import User, ProjectContext, ApiContract, MockApiConfig
from ..security import current_user
from .. import services, context_service as cs
from ..context_schemas import ContextIn, ContextRevision, ContextOut, ContractIn, ContractOut, VersionComparison, MockConfigIn, MockConfigOut

router = APIRouter(prefix='/api/v1/projects/{project_id}')
DB = Annotated[Session, Depends(get_db)]
Current = Annotated[User, Depends(current_user)]

def is_host(db, project_id, user_id): return services.membership(db, project_id, user_id).role == 'HOST'

@router.post('/contexts', response_model=ContextOut, status_code=201)
def create_context(project_id: str, body: ContextIn, user: Current, db: DB):
    services.membership(db, project_id, user.id)
    return cs.output(db, cs.create(db, ProjectContext, project_id, user.id, body))

@router.get('/contexts', response_model=list[ContextOut])
def contexts(project_id: str, user: Current, db: DB, context_type: str | None = None, published_only: bool = False):
    host = is_host(db, project_id, user.id)
    query = select(ProjectContext).where(ProjectContext.project_id == project_id)
    if context_type: query = query.where(ProjectContext.context_type == context_type)
    rows = db.scalars(query.order_by(ProjectContext.created_at.desc())).all()
    rows = [r for r in rows if (not published_only or r.approval_status == 'PUBLISHED') and cs.allowed_for_member(r, host)]
    return [cs.output(db, r) for r in rows]

@router.get('/contexts/{context_id}', response_model=ContextOut)
def context(project_id: str, context_id: str, user: Current, db: DB):
    host = is_host(db, project_id, user.id)
    row = cs.record(db, ProjectContext, context_id, project_id)
    if not cs.allowed_for_member(row, host): raise HTTPException(404, 'Document version not found')
    return cs.output(db, row)

@router.post('/contexts/{context_id}/versions', response_model=ContextOut, status_code=201)
def revise_context(project_id: str, context_id: str, body: ContextRevision, user: Current, db: DB):
    services.membership(db, project_id, user.id)
    row = cs.record(db, ProjectContext, context_id, project_id)
    if row.created_by != user.id and not is_host(db, project_id, user.id): raise HTTPException(403, 'Only the creator or host can revise')
    return cs.output(db, cs.revise(db, row, user.id, body.model_dump()))

@router.get('/contexts/{context_id}/versions', response_model=list[ContextOut])
def context_history(project_id: str, context_id: str, user: Current, db: DB):
    host = is_host(db, project_id, user.id)
    row = cs.record(db, ProjectContext, context_id, project_id)
    return [cs.output(db, x) for x in cs.visible_versions(db, ProjectContext, project_id, row.document_id, host)]

@router.get('/contexts/{context_id}/compare/{other_id}', response_model=VersionComparison)
def compare_context(project_id: str, context_id: str, other_id: str, user: Current, db: DB):
    host = is_host(db, project_id, user.id)
    first = cs.record(db, ProjectContext, context_id, project_id); second = cs.record(db, ProjectContext, other_id, project_id)
    if not all(cs.allowed_for_member(x, host) for x in (first,second)): raise HTTPException(404, 'Document version not found')
    return cs.compare(first,second)

@router.post('/contexts/{context_id}/approve', response_model=ContextOut)
def approve_context(project_id: str, context_id: str, user: Current, db: DB):
    services.host(db, project_id, user.id)
    return cs.output(db, cs.decide(db, cs.record(db, ProjectContext, context_id, project_id), user.id, 'APPROVED'))

@router.post('/contexts/{context_id}/reject', response_model=ContextOut)
def reject_context(project_id: str, context_id: str, user: Current, db: DB):
    services.host(db, project_id, user.id)
    return cs.output(db, cs.decide(db, cs.record(db, ProjectContext, context_id, project_id), user.id, 'REJECTED'))

@router.post('/contexts/{context_id}/publish', response_model=ContextOut)
def publish_context(project_id: str, context_id: str, user: Current, db: DB):
    services.host(db, project_id, user.id)
    return cs.output(db, cs.decide(db, cs.record(db, ProjectContext, context_id, project_id), user.id, 'PUBLISHED'))

@router.get('/contexts/{context_id}/impact')
def context_impact(project_id: str, context_id: str, user: Current, db: DB):
    host = is_host(db, project_id, user.id)
    row = cs.record(db, ProjectContext, context_id, project_id)
    if not cs.allowed_for_member(row, host): raise HTTPException(404, 'Document version not found')
    return cs.impact(db, row)

@router.get('/schemas', response_model=list[ContextOut])
def schemas(project_id: str, user: Current, db: DB):
    return contexts(project_id, user, db, context_type='DATABASE_SCHEMA', published_only=True)

@router.post('/schemas', response_model=ContextOut, status_code=201)
def create_schema(project_id: str, body: ContextIn, user: Current, db: DB):
    if body.context_type != 'DATABASE_SCHEMA': raise HTTPException(422, 'Use DATABASE_SCHEMA context type')
    return create_context(project_id, body, user, db)

@router.post('/contracts', response_model=ContractOut, status_code=201)
def create_contract(project_id: str, body: ContractIn, user: Current, db: DB):
    services.membership(db, project_id, user.id)
    return cs.output(db, cs.create(db, ApiContract, project_id, user.id, body))

@router.post('/contracts/validate')
def validate_contract(project_id: str, body: ContractIn, user: Current, db: DB):
    services.membership(db, project_id, user.id)
    return {'valid': True, 'format': 'JSON Schema 2020-12', 'openapi': '3.1'}

@router.get('/contracts', response_model=list[ContractOut])
def contracts(project_id: str, user: Current, db: DB, published_only: bool = False):
    host = is_host(db, project_id, user.id)
    rows = db.scalars(select(ApiContract).where(ApiContract.project_id == project_id).order_by(ApiContract.created_at.desc())).all()
    return [cs.output(db,r) for r in rows if cs.allowed_for_member(r,host) and (not published_only or r.approval_status == 'PUBLISHED')]

@router.get('/contracts/approved', response_model=list[ContractOut])
def approved_contracts(project_id: str, user: Current, db: DB):
    services.membership(db, project_id, user.id)
    rows = db.scalars(select(ApiContract).where(ApiContract.project_id == project_id, ApiContract.approval_status == 'PUBLISHED')).all()
    latest = {}
    for row in rows:
        if row.document_id not in latest or row.version > latest[row.document_id].version: latest[row.document_id] = row
    return [cs.output(db,r) for r in latest.values()]

@router.get('/contracts/openapi')
def published_openapi(project_id: str, user: Current, db: DB):
    rows = approved_contracts(project_id, user, db)
    paths: dict = {}
    for row in rows:
        operation = {
            'operationId': f'contract_{row["document_id"].replace("-", "_")}',
            'summary': row['name'],
            'responses': {'200': {'description': 'Success', 'content': {'application/json': {'schema': row['response_schema']}}}},
        }
        if row['request_schema']:
            operation['requestBody'] = {'required': True, 'content': {'application/json': {'schema': row['request_schema']}}}
        for code, schema in row['error_responses'].items():
            operation['responses'][code] = {'description': 'Error', 'content': {'application/json': {'schema': schema}}}
        if row['authentication_required']:
            operation['security'] = [{'BearerAuth': []}]
        paths.setdefault(row['endpoint'], {})[row['method'].lower()] = operation
    return {'openapi': '3.1.0', 'info': {'title': f'MeshMind project {project_id} approved contracts', 'version': '1.0.0'}, 'paths': paths, 'components': {'securitySchemes': {'BearerAuth': {'type': 'http', 'scheme': 'bearer'}}}}

@router.get('/contracts/{contract_id}', response_model=ContractOut)
def contract(project_id: str, contract_id: str, user: Current, db: DB):
    host = is_host(db, project_id, user.id)
    row = cs.record(db, ApiContract, contract_id, project_id)
    if not cs.allowed_for_member(row, host): raise HTTPException(404, 'Document version not found')
    return cs.output(db,row)

@router.post('/contracts/{contract_id}/versions', response_model=ContractOut, status_code=201)
def revise_contract(project_id: str, contract_id: str, body: ContractIn, user: Current, db: DB):
    services.membership(db, project_id, user.id)
    row = cs.record(db, ApiContract, contract_id, project_id)
    if row.created_by != user.id and not is_host(db,project_id,user.id): raise HTTPException(403, 'Only creator or host can revise')
    return cs.output(db,cs.revise(db,row,user.id,body.model_dump()))

@router.get('/contracts/{contract_id}/versions', response_model=list[ContractOut])
def contract_history(project_id: str, contract_id: str, user: Current, db: DB):
    host = is_host(db,project_id,user.id)
    row = cs.record(db,ApiContract,contract_id,project_id)
    return [cs.output(db,x) for x in cs.visible_versions(db,ApiContract,project_id,row.document_id,host)]

@router.get('/contracts/{contract_id}/compare/{other_id}', response_model=VersionComparison)
def compare_contract(project_id: str, contract_id: str, other_id: str, user: Current, db: DB):
    host = is_host(db,project_id,user.id)
    first = cs.record(db,ApiContract,contract_id,project_id); second = cs.record(db,ApiContract,other_id,project_id)
    if not all(cs.allowed_for_member(x,host) for x in (first,second)): raise HTTPException(404, 'Document version not found')
    return cs.compare(first,second)

@router.post('/contracts/{contract_id}/approve', response_model=ContractOut)
def approve_contract(project_id: str, contract_id: str, user: Current, db: DB):
    services.host(db,project_id,user.id)
    return cs.output(db,cs.decide(db,cs.record(db,ApiContract,contract_id,project_id),user.id,'APPROVED'))

@router.post('/contracts/{contract_id}/reject', response_model=ContractOut)
def reject_contract(project_id: str, contract_id: str, user: Current, db: DB):
    services.host(db,project_id,user.id)
    return cs.output(db,cs.decide(db,cs.record(db,ApiContract,contract_id,project_id),user.id,'REJECTED'))

@router.post('/contracts/{contract_id}/publish', response_model=ContractOut)
def publish_contract(project_id: str, contract_id: str, user: Current, db: DB):
    services.host(db,project_id,user.id)
    return cs.output(db,cs.decide(db,cs.record(db,ApiContract,contract_id,project_id),user.id,'PUBLISHED'))

@router.get('/contracts/{contract_id}/impact')
def contract_impact(project_id: str, contract_id: str, user: Current, db: DB):
    host = is_host(db,project_id,user.id)
    row = cs.record(db,ApiContract,contract_id,project_id)
    if not cs.allowed_for_member(row,host): raise HTTPException(404, 'Document version not found')
    return cs.impact(db,row)

@router.put('/contracts/{contract_id}/mock', response_model=MockConfigOut)
def set_mock(project_id: str, contract_id: str, body: MockConfigIn, user: Current, db: DB):
    services.host(db,project_id,user.id)
    contract = cs.record(db,ApiContract,contract_id,project_id)
    if contract.approval_status != 'PUBLISHED' or cs.published_version(db,ApiContract,project_id,contract.document_id) != contract.version:
        raise HTTPException(409, 'Mock requires the latest published contract')
    errors = list(Draft202012Validator(contract.response_schema).iter_errors(body.response_body))
    if errors: raise HTTPException(422, 'Mock response does not satisfy response schema')
    row = db.scalar(select(MockApiConfig).where(MockApiConfig.contract_id == contract_id))
    if row is None:
        row = MockApiConfig(project_id=project_id, contract_id=contract_id, created_by=user.id, response_body=body.response_body, enabled=body.enabled)
        db.add(row)
    else:
        row.response_body = body.response_body; row.enabled = body.enabled
    db.commit(); db.refresh(row)
    return {**{c.name:getattr(row,c.name) for c in row.__table__.columns},'label':'MOCK_DATA'}

@router.get('/contracts/{contract_id}/mock', response_model=MockConfigOut)
def get_mock(project_id: str, contract_id: str, user: Current, db: DB):
    services.membership(db,project_id,user.id)
    cs.record(db,ApiContract,contract_id,project_id)
    row = db.scalar(select(MockApiConfig).where(MockApiConfig.contract_id == contract_id))
    if row is None: raise HTTPException(404, 'Mock configuration not found')
    return {**{c.name:getattr(row,c.name) for c in row.__table__.columns},'label':'MOCK_DATA'}
