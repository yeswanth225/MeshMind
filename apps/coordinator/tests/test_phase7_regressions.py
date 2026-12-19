from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app
from app.config import settings
from app.models import (User,Project,Device,Membership,AgentWorkspace,AgentEvent,GitReport,
                        ApiContract,ConflictRecord,ConflictStatusChange,utcnow)
from app.conflict_engine import ApiContractValidator,ConflictAnalyzer

def contract():
    return SimpleNamespace(id='contract-1',name='Items',endpoint='/items',method='POST',version=1,
        request_schema={'type':'object','required':['name'],'properties':{'name':{'type':'string'}}},
        response_schema={'type':'object','required':['id'],'properties':{'id':{'type':'string'}}},
        error_responses={},authentication_required=True)

def inventory(**changes):
    endpoint={'path':'/items','method':'POST','request_schema':contract().request_schema,
              'response_schema':contract().response_schema,'authentication_required':True,'status_codes':[201]}
    endpoint.update(changes)
    return {'workspace_id':'workspace-1','endpoints':[endpoint]}

def test_contract_verification_states():
    validator=ApiContractValidator();c=contract()
    assert validator.evaluate([c],[])[0]['status']=='UNVERIFIED'
    assert validator.evaluate([c],[{'workspace_id':'w','endpoints':[]}])[0]['status']=='UNVERIFIED'
    assert validator.evaluate([c],[{'workspace_id':'w','endpoints':[{'path':'/items','method':'POST','request_schema':{'type':'bad'},'response_schema':{}}]}])[0]['status']=='UNVERIFIED'
    assert validator.evaluate([c],[inventory()])[0]['status']=='PASSED'
    wrong=inventory(request_schema={'type':'object','properties':{'name':{'type':'integer'}}})
    outcome=validator.evaluate([c],[wrong])[0]
    assert outcome['status']=='FAILED' and outcome['issues']
    assert validator.check([c],[])[0]['evidence']['verification_status']=='UNVERIFIED'
    assert validator.check([c],[inventory()])==[]

def database():
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)

def setup_overlap(db):
    users=[User(email=f'overlap-{i}@example.com',password_hash='x') for i in range(2)]
    db.add_all(users);db.flush()
    project=Project(name='P',repository_url='https://github.com/acme/p',owner_id=users[0].id)
    db.add(project);db.flush()
    devices=[]
    for i,user in enumerate(users):
        device=Device(user_id=user.id,project_id=project.id,device_name=f'd{i}',operating_system='Linux',agent_version='1')
        db.add(device);db.flush();devices.append(device)
        db.add(AgentEvent(event_id=str(uuid4()),event_type='file.changed',project_id=project.id,device_id=device.id,user_id=user.id,
            timestamp=utcnow(),received_at=utcnow(),metadata_json={'path':'shared.txt','branch':f'feature/{i}'}))
        db.add(GitReport(project_id=project.id,device_id=device.id,user_id=user.id,branch=f'feature/{i}',changed_files=['shared.txt'],
            commits=[],clean=False,collected_at=utcnow(),received_at=utcnow()))
    db.commit();return project,users,devices

def report(db,project,device,clean=True,age=timedelta(0)):
    now=utcnow()-age
    db.add(GitReport(project_id=project.id,device_id=device.id,user_id=device.user_id,
        branch=f'feature/{0 if device.device_name=="d0" else 1}',changed_files=[] if clean else ['shared.txt'],
        commits=[],clean=clean,collected_at=now,received_at=now))
    db.commit()

def test_overlap_requires_complete_fresh_clean_evidence_and_reopens():
    Session=database()
    with Session() as db:
        project,users,devices=setup_overlap(db)
        assert ConflictAnalyzer().run(db,project.id,'main')==1
        row=db.scalar(select(ConflictRecord).where(ConflictRecord.project_id==project.id,ConflictRecord.conflict_type=='FILE_OVERLAP'))
        assert row.resolution_status=='OPEN'
        report(db,project,devices[0],clean=True)
        ConflictAnalyzer().run(db,project.id,'main');assert row.resolution_status=='OPEN'
        assert 'incomplete' in row.evidence['lifecycle_reason']
        report(db,project,devices[1],clean=False)
        ConflictAnalyzer().run(db,project.id,'main');assert row.resolution_status=='OPEN'
        assert 'still reports' in row.evidence['lifecycle_reason']
        report(db,project,devices[1],clean=True,age=timedelta(hours=2))
        ConflictAnalyzer().run(db,project.id,'main');assert row.resolution_status=='OPEN'
        report(db,project,devices[1],clean=True)
        ConflictAnalyzer().run(db,project.id,'main');assert row.resolution_status=='RESOLVED'
        history=db.scalars(select(ConflictStatusChange).where(ConflictStatusChange.conflict_id==row.id)).all()
        assert [h.new_status for h in history]==['OPEN','RESOLVED']
        assert 'fresh clean' in history[-1].reason
        for i,device in enumerate(devices):
            db.add(AgentEvent(event_id=str(uuid4()),event_type='file.changed',project_id=project.id,device_id=device.id,user_id=device.user_id,
                timestamp=utcnow(),received_at=utcnow(),metadata_json={'path':'shared.txt','branch':f'feature/{i}'}))
            report(db,project,device,clean=False)
        db.commit();ConflictAnalyzer().run(db,project.id,'main')
        assert row.resolution_status=='OPEN'
        assert [h.new_status for h in db.scalars(select(ConflictStatusChange).where(ConflictStatusChange.conflict_id==row.id)).all()]==['OPEN','RESOLVED','OPEN']

def test_merge_event_round_trip_and_invalid_inventory_http():
    Session=database();settings.jwt_secret='phase7-regression-secret-at-least-32-characters'
    def override():
        with Session() as db: yield db
    app.dependency_overrides[get_db]=override
    try:
        with TestClient(app) as client:
            email='phase7api@example.com';password='long-secure-password'
            assert client.post('/api/v1/auth/register',json={'email':email,'password':password}).status_code==201
            token=client.post('/api/v1/auth/login',json={'email':email,'password':password}).json()['access_token']
            header={'Authorization':f'Bearer {token}'}
            project=client.post('/api/v1/projects',headers=header,json={'name':'P','repository_url':'https://github.com/acme/p'}).json()['id']
            device=client.post('/api/v1/devices/register',headers=header,json={'project_id':project,'device_name':'D','operating_system':'Linux','agent_version':'1'}).json()['id']
            credential=client.post(f'/api/v1/devices/{device}/enroll',headers=header).json()['device_token']
            workspace=str(uuid4())
            with Session() as db:
                db.add(AgentWorkspace(project_id=project,device_id=device,workspace_id=workspace,repository_url='https://github.com/acme/p'));db.commit()
            agent={'Authorization':f'Bearer {credential}'}
            merge=client.post('/api/v1/agents/merge-check',headers=agent,json={'workspace_id':workspace,'branch':'feature/a','target_branch':'main','conflicted':True,'summary':'CONFLICT (content): a.txt'})
            assert merge.status_code==201
            result=client.get(f'/api/v1/projects/{project}/events',headers=header)
            assert result.status_code==200
            assert result.json()[0]['event_type']=='git.merge-check' and result.json()[0]['metadata']['conflicted'] is True
            invalid=client.post('/api/v1/agents/implementation-inventory',headers=agent,json={'workspace_id':workspace,'endpoints':[{'path':'/items','method':'POST','request_schema':{'type':'invalid'},'response_schema':{}}]})
            assert invalid.status_code==422
    finally: app.dependency_overrides.clear()
