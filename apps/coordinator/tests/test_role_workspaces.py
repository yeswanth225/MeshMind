import base64,hashlib
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base,get_db
from app.main import app
from app.config import settings
from app.api import agent as agent_api
from app.models import DistributedWorkItem,DistributedWorkload,Device,WorkerProfile,ValidationResult,utcnow

@pytest.fixture
def environment(monkeypatch):
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine);Session=sessionmaker(bind=engine)
    def override():
        with Session() as db:yield db
    app.dependency_overrides[get_db]=override
    monkeypatch.setattr(agent_api,'SessionLocal',Session)
    from app import main
    monkeypatch.setattr(main,'SessionLocal',Session)
    monkeypatch.setattr(settings,'jwt_secret','role-workspace-test-secret-longer-than-32-characters')
    agent_api.hub.clients.clear();agent_api.hub.credentials.clear()
    try:
        with TestClient(app) as client:
            def account(email):
                assert client.post('/api/v1/auth/register',json={'email':email,'password':'long-role-testing-password'}).status_code==201
                token=client.post('/api/v1/auth/login',json={'email':email,'password':'long-role-testing-password'}).json()['access_token']
                headers={'Authorization':f'Bearer {token}'}
                return headers,client.get('/api/v1/auth/me',headers=headers).json()['id'],token
            host=account('workspace-host@example.com');one=account('workspace-one@example.com');two=account('workspace-two@example.com')
            project=client.post('/api/v1/projects',headers=host[0],json={'name':'Role workspace','repository_url':'https://github.com/example/workspace'}).json()['id']
            for person in (one,two):
                invite=client.post(f'/api/v1/projects/{project}/invitations',headers=host[0],json={}).json()
                assert client.post('/api/v1/invitations/join',headers=person[0],json={'code':invite['code']}).status_code==200
            devices=[]
            for number,person in enumerate((one,two)):
                setup=client.post(f'/api/v1/projects/{project}/agent-enrollment-codes',headers=person[0]).json()['code']
                device=client.post('/api/v1/agents/enrollment/redeem',json={'code':setup,'device_name':f'Laptop {number+1}','operating_system':'Windows','agent_version':'0.2'}).json()['device_id']
                devices.append(device)
            yield client,Session,project,host,one,two,devices
    finally:
        app.dependency_overrides.clear();agent_api.hub.clients.clear();agent_api.hub.credentials.clear();engine.dispose()

def test_host_member_scopes_and_direct_permission_denials(environment):
    c,Session,pid,host,one,two,devices=environment
    tasks=[]
    for person,device in zip((one,two),devices):
        task=c.post(f'/api/v1/projects/{pid}/tasks',headers=host[0],json={'title':device}).json()['id']
        assert c.post(f'/api/v1/tasks/{task}/assign',headers=host[0],json={'user_id':person[1],'device_id':device}).status_code==200
        tasks.append(task)
    assert c.get(f'/api/v1/projects/{pid}/workspace',headers=host[0]).json()['role']=='HOST'
    snapshot=c.get(f'/api/v1/projects/{pid}/workspace',headers=one[0]);assert snapshot.status_code==200,snapshot.text
    data=snapshot.json();assert data['role']=='DEVELOPER'
    assert [d['id'] for d in data['devices']]==[devices[0]]
    assert [t['id'] for t in data['tasks']]==[tasks[0]]
    assert [m['user_id'] for m in data['members']]==[one[1]]
    assert data['metrics']['enrolled_devices']==1 and data['metrics']['online_devices']==0
    assert [d['id'] for d in c.get(f'/api/v1/devices?project_id={pid}',headers=one[0]).json()]==[devices[0]]
    assert c.get(f'/api/v1/tasks/{tasks[1]}',headers=one[0]).status_code==404
    assert c.get(f'/api/v1/tasks/{tasks[1]}/artifacts',headers=one[0]).status_code==404
    for path in ('connectivity','invitations','network-lab','conflicts','validation-results'):
        assert c.get(f'/api/v1/projects/{pid}/{path}',headers=one[0]).status_code==403,path
    assert c.post(f'/api/v1/projects/{pid}/invitations',headers=one[0],json={}).status_code==403
    assert c.post(f'/api/v1/projects/{pid}/members',headers=one[0],json={'email':'workspace-two@example.com'}).status_code==403
    assert c.patch(f'/api/v1/projects/{pid}/members/{one[1]}',headers=one[0],json={'role':'HOST'}).status_code==403
    assert c.post(f'/api/v1/devices/{devices[1]}/deactivate',headers=one[0]).status_code==403
    assert c.post(f'/api/v1/projects/{pid}/workloads',headers=one[0],json={'title':'forbidden'}).status_code==403
    assert c.post(f'/api/v1/tasks/{tasks[0]}/complete',headers=one[0]).status_code==403
    assert c.get(f'/api/v1/projects/{pid}/connectivity',headers=host[0]).json()['health']=='ok'
    assert c.post(f'/api/v1/devices/{devices[1]}/deactivate',headers=host[0]).status_code==204

def test_single_use_revoked_invalid_invites_and_member_task_evidence(environment):
    c,Session,pid,host,one,two,devices=environment
    invitation=c.post(f'/api/v1/projects/{pid}/invitations',headers=host[0],json={}).json()
    assert c.delete(f'/api/v1/projects/{pid}/invitations/{invitation["id"]}',headers=one[0]).status_code==403
    assert c.delete(f'/api/v1/projects/{pid}/invitations/{invitation["id"]}',headers=host[0]).status_code==204
    assert c.get(f'/api/v1/invitations/{invitation["code"]}').status_code==404
    assert c.post('/api/v1/invitations/join',headers=one[0],json={'code':'invalid'}).status_code==404
    rows=c.get(f'/api/v1/projects/{pid}/invitations',headers=host[0]).json()
    assert sum(i['status']=='USED' for i in rows)==2
    tid=c.post(f'/api/v1/projects/{pid}/tasks',headers=host[0],json={'title':'Validated member submission'}).json()['id']
    c.post(f'/api/v1/tasks/{tid}/assign',headers=host[0],json={'user_id':one[1],'device_id':devices[0]})
    endpoint=f'/api/v1/tasks/{tid}/member-action'
    assert c.post(endpoint,headers=two[0],json={'action':'accept'}).status_code==404
    assert c.post(endpoint,headers=one[0],json={'action':'accept'}).json()['status']=='ACCEPTED'
    assert c.post(endpoint,headers=one[0],json={'action':'accept'}).status_code==409
    assert c.post(endpoint,headers=one[0],json={'action':'start'}).json()['status']=='IN_PROGRESS'
    assert c.post(endpoint,headers=one[0],json={'action':'progress','progress':45}).json()['progress']==45
    assert c.post(endpoint,headers=one[0],json={'action':'progress','progress':20}).status_code==409
    assert c.post(endpoint,headers=one[0],json={'action':'submit'}).status_code==422
    with Session() as db:
        result=ValidationResult(project_id=pid,task_id=tid,device_id=devices[0],check_type='UNIT_TEST',status='PASSED',command_identifier='approved-check',started_at=utcnow(),completed_at=utcnow(),output_summary='',failure_summary='',execution_metadata={})
        db.add(result);db.commit();rid=result.id
    assert c.post(endpoint,headers=one[0],json={'action':'submit','validation_result_id':rid}).json()['status']=='SUBMITTED_FOR_REVIEW'
    assert c.post(f'/api/v1/tasks/{tid}/status',headers=one[0],json={'status':'APPROVED'}).status_code==403
    assert c.post(f'/api/v1/tasks/{tid}/status',headers=host[0],json={'status':'APPROVED'}).json()['status']=='APPROVED'

def test_workload_item_and_artifact_isolation_and_scoped_stream(environment):
    c,Session,pid,host,one,two,devices=environment
    wid=c.post(f'/api/v1/projects/{pid}/workloads',headers=host[0],json={'title':'Scoped workload','eligible_device_ids':[devices[0]]}).json()['id']
    tid=c.post(f'/api/v1/projects/{pid}/tasks',headers=host[0],json={'title':'Private inputs'}).json()['id']
    c.post(f'/api/v1/tasks/{tid}/assign',headers=host[0],json={'user_id':two[1]})
    raw=b'private task input';sha=hashlib.sha256(raw).hexdigest()
    artifact=c.post(f'/api/v1/tasks/{tid}/artifacts',headers=host[0],json={'file_name':'private.txt','direction':'INPUT','sha256':sha,'content_base64':base64.b64encode(raw).decode()}).json()['id']
    with Session() as db:
        for seq,(person,device) in enumerate(zip((one,two),devices)):
            db.add(DistributedWorkItem(workload_id=wid,sequence=seq,assigned_user_id=person[1],assigned_device_id=device,status='RUNNING',total_units=1))
        db.commit()
    detail=c.get(f'/api/v1/workloads/{wid}',headers=one[0]).json()
    assert len(detail['items'])==1 and detail['items'][0]['assigned_device_id']==devices[0]
    assert {worker['device_id'] for worker in detail['workers']}=={devices[0]}
    assert c.get(f'/api/v1/projects/{pid}/artifacts/task/{artifact}',headers=one[0]).status_code==404
    assert c.get(f'/api/v1/projects/{pid}/artifacts/task/{artifact}',headers=two[0]).status_code==200
    with c.websocket_connect(f'/api/v1/projects/{pid}/stream') as ws:
        ws.send_json({'type':'auth','token':one[2]});assert ws.receive_json()['type']=='ready'
        c.portal.call(agent_api.hub.broadcast,pid,{'type':'event','event':{'user_id':two[1],'metadata':{'private':'hidden'}}})
        assert ws.receive_json()=={'type':'workspace.updated'}

def test_worker_selection_never_claims_other_project_or_excluded_device(environment):
    c,Session,pid,host,one,two,devices=environment
    own_id=c.post(f'/api/v1/projects/{pid}/workloads',headers=host[0],json={'title':'Selected worker only','eligible_device_ids':[devices[0]]}).json()['id']
    other_project=c.post('/api/v1/projects',headers=host[0],json={'name':'Different project','repository_url':'https://github.com/example/other'}).json()['id']
    other_id=c.post(f'/api/v1/projects/{other_project}/workloads',headers=host[0],json={'title':'Other project priority','priority':5}).json()['id']
    from app.workload_service import claim_next
    with Session() as db:
        for wid in (other_id,own_id):
            db.get(DistributedWorkload,wid).status='QUEUED'
            db.add(DistributedWorkItem(workload_id=wid,sequence=0,status='QUEUED',total_units=1))
        for device_id in devices:
            device=db.get(Device,device_id);device.connection_status='CONNECTED';device.last_seen_at=utcnow()
            db.add(WorkerProfile(device_id=device_id,max_concurrency=1,handler_ids=['image.resize.v1'],cpu_cores=2,total_memory_bytes=1024,available_memory_bytes=512,reported_at=utcnow()))
        db.commit()
        assert claim_next(db,db.get(Device,devices[1])) is None
        result=claim_next(db,db.get(Device,devices[0]))
        assert result and result[1].id==own_id
    assert c.get(f'/api/v1/workloads/{other_id}',headers=one[0]).status_code==404
