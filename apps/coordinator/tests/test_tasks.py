from fastapi.testclient import TestClient
import base64,hashlib
from datetime import timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app
from app.config import settings
from app.models import ValidationResult, Task, utcnow

def test_task_workflow():
    engine = create_engine('sqlite://', connect_args={'check_same_thread':False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    def override():
        with Session() as db: yield db
    app.dependency_overrides[get_db] = override
    settings.jwt_secret = 'testing-secret-must-be-at-least-32-characters'
    try:
        with TestClient(app) as c:
            def user(email):
                c.post('/api/v1/auth/register', json={'email':email,'password':'a-long-secure-password'})
                token = c.post('/api/v1/auth/login', json={'email':email,'password':'a-long-secure-password'}).json()['access_token']
                headers = {'Authorization':f'Bearer {token}'}
                return headers, c.get('/api/v1/auth/me',headers=headers).json()['id']
            host, host_id = user('taskhost@example.com')
            dev, dev_id = user('taskdev@example.com')
            project = c.post('/api/v1/projects',headers=host,json={'name':'Tasks','repository_url':'https://github.com/example/repo'}).json()['id']
            c.post(f'/api/v1/projects/{project}/members',headers=host,json={'email':'taskdev@example.com','role':'DEVELOPER'})
            path = f'/api/v1/projects/{project}/tasks'
            a = c.post(path,headers=host,json={'title':'Foundation'}); assert a.status_code == 201, a.text
            b = c.post(path,headers=host,json={'title':'Feature'}); assert b.status_code == 201, b.text
            aid, bid = a.json()['id'], b.json()['id']
            assert c.post(path,headers=dev,json={'title':'Forbidden'}).status_code == 403
            assert c.get(path,headers=dev).status_code == 200
            assert c.post(f'/api/v1/tasks/{bid}/dependencies',headers=host,json={'depends_on_id':aid}).status_code == 201
            assert c.post(f'/api/v1/tasks/{aid}/dependencies',headers=host,json={'depends_on_id':bid}).status_code == 409
            assert c.post(f'/api/v1/tasks/{bid}/status',headers=host,json={'status':'READY'}).status_code == 409
            assert c.post(f'/api/v1/tasks/{aid}/status',headers=host,json={'status':'READY'}).status_code == 200
            device_response=c.post('/api/v1/devices/register',headers=dev,json={'project_id':project,'device_name':'Test laptop','operating_system':'Linux','agent_version':'0.1'})
            assert device_response.status_code==201,device_response.text
            device=device_response.json()['id']
            result = c.post(f'/api/v1/tasks/{aid}/assign',headers=host,json={'user_id':dev_id,'device_id':device})
            assert result.status_code == 200 and result.json()['status']=='PENDING_ACCEPTANCE' and result.json()['branch_name'].startswith('feature/task-')
            assert c.get(path+'?assigned_to_me=true',headers=dev).json()[0]['id'] == aid
            device_token=c.post(f'/api/v1/devices/{device}/enroll',headers=dev).json()['device_token']
            agent={'Authorization':f'Bearer {device_token}'}
            assert c.post(f'/api/v1/agents/tasks/{aid}/start',headers=agent).status_code==409
            assert c.post(f'/api/v1/agents/tasks/{aid}/accept',headers=agent).json()['status']=='ACCEPTED'
            assert c.post(f'/api/v1/agents/tasks/{aid}/accept',headers=agent).status_code==409
            assert c.post(f'/api/v1/agents/tasks/{aid}/start',headers=agent).json()['status']=='IN_PROGRESS'
            assert c.post(f'/api/v1/agents/tasks/{aid}/progress',headers=agent,json={'completed_units':2,'total_units':10,'detail':'reported units'}).json()['progress']==20
            assert c.post(f'/api/v1/agents/tasks/{aid}/progress',headers=agent,json={'completed_units':1,'total_units':10}).status_code==409
            assert c.post(f'/api/v1/agents/tasks/{aid}/progress',headers=agent,json={'completed_units':11,'total_units':10}).status_code==422
            assert c.post(f'/api/v1/tasks/{aid}/status',headers=dev,json={'status':'COMPLETED'}).status_code==403
            assert c.post(f'/api/v1/agents/tasks/{aid}/submit',headers=agent,json={'evidence':{}}).status_code==422
            assert c.post(f'/api/v1/agents/tasks/{aid}/fail',headers=agent,json={'reason':'controlled failure'}).json()['status']=='FAILED'
            assert c.post(f'/api/v1/tasks/{aid}/assign',headers=host,json={'user_id':dev_id,'device_id':device}).json()['status']=='PENDING_ACCEPTANCE'
            assert c.post(f'/api/v1/agents/tasks/{aid}/accept',headers=agent).json()['status']=='ACCEPTED'
            assert c.post(f'/api/v1/agents/tasks/{aid}/start',headers=agent).json()['status']=='IN_PROGRESS'
            assert c.post(f'/api/v1/agents/tasks/{aid}/submit',headers=agent,json={'evidence':{}}).status_code==422
            # Only a real persisted PASSED validation result can submit the work.
            with Session() as db:
                db.add(ValidationResult(id='phase11-valid',project_id=project,task_id=aid,device_id=device,check_type='UNIT_TEST',status='PASSED',command_identifier='unit',started_at=utcnow(),completed_at=utcnow(),output_summary='controlled test result',failure_summary='',execution_metadata={}))
                db.commit()
            assert c.post(f'/api/v1/agents/tasks/{aid}/submit',headers=agent,json={'evidence':{'validation_result_id':'phase11-valid'}}).json()['status']=='SUBMITTED_FOR_REVIEW'
            assert c.post(f'/api/v1/tasks/{aid}/status',headers=host,json={'status':'APPROVED'}).json()['status']=='APPROVED'
            assert c.post(f'/api/v1/tasks/{aid}/complete',headers=host).status_code == 200
            assert c.get(f'/api/v1/tasks/{bid}',headers=host).json()['blocked_by'] == []
            assert c.post(f'/api/v1/tasks/{bid}/status',headers=host,json={'status':'READY'}).status_code == 200
            assert len(c.get(f'/api/v1/tasks/{aid}/activity',headers=host).json()) >= 4
            assert c.patch(f'/api/v1/tasks/{bid}',headers=host,json={'title':'Feature 2'}).json()['title'] == 'Feature 2'
            report = {'device_id':device,'branch':result.json()['branch_name'],'ahead':1,'behind':0,'changed_files':['src/example.ts'],'commits':[],'clean':False,'collected_at':'2026-12-19T12:00:00Z'}
            assert c.post(f'/api/v1/projects/{project}/git-reports',headers=host,json=report).status_code == 422
            posted = c.post(f'/api/v1/projects/{project}/git-reports',headers=dev,json=report)
            assert posted.status_code == 201, posted.text
            assert c.get(f'/api/v1/projects/{project}/git-reports',headers=host).json()[0]['branch'] == report['branch']
            expiring=c.post(path,headers=host,json={'title':'Expire a pending assignment'}).json()
            assert c.post(f'/api/v1/tasks/{expiring["id"]}/assign',headers=host,json={'user_id':dev_id,'device_id':device}).json()['status']=='PENDING_ACCEPTANCE'
            with Session() as db:
                row=db.get(Task,expiring['id']);row.lease_expires_at=utcnow()-timedelta(seconds=1);db.commit()
            assert expiring['id'] not in [row['id'] for row in c.get('/api/v1/agents/tasks',headers=agent).json()]
            assert c.get(f'/api/v1/tasks/{expiring["id"]}',headers=host).json()['status']=='READY'
            assert any(event['action']=='ASSIGNMENT_EXPIRED' for event in c.get(f'/api/v1/tasks/{expiring["id"]}/activity',headers=host).json())
            run_task=c.post(path,headers=host,json={'title':'Allowlisted execution'}).json()
            assert c.post(f'/api/v1/tasks/{run_task["id"]}/assign',headers=host,json={'user_id':dev_id,'device_id':device}).json()['status']=='PENDING_ACCEPTANCE'
            device_token=c.post(f'/api/v1/devices/{device}/enroll',headers=dev).json()['device_token']
            agent={'Authorization':f'Bearer {device_token}'}
            assert c.post(f'/api/v1/agents/tasks/{run_task["id"]}/accept',headers=agent).json()['status']=='ACCEPTED'
            assert c.post(f'/api/v1/agents/tasks/{run_task["id"]}/accept',headers=agent).status_code==409
            assert c.post(f'/api/v1/agents/tasks/{run_task["id"]}/start',headers=agent).json()['status']=='IN_PROGRESS'
            assert c.post(f'/api/v1/agents/tasks/{run_task["id"]}/progress',headers=agent,json={'completed_units':2,'total_units':10,'detail':'2 actual units'}).json()['progress']==20
            payload=b'verified output bytes';digest=hashlib.sha256(payload).hexdigest();encoded=base64.b64encode(payload).decode()
            assert c.post(f'/api/v1/tasks/{run_task["id"]}/artifacts',headers=host,json={'file_name':'input.bin','direction':'INPUT','sha256':digest,'content_base64':encoded}).status_code==201
            assert c.post(f'/api/v1/tasks/{run_task["id"]}/artifacts',headers=host,json={'file_name':'input.bin','direction':'INPUT','sha256':'0'*64,'content_base64':encoded}).status_code==422
            assert c.post(f'/api/v1/tasks/{run_task["id"]}/artifacts',headers=dev,json={'file_name':'input.bin','direction':'INPUT','sha256':digest,'content_base64':encoded}).status_code==403
            uploaded=c.post(f'/api/v1/agents/tasks/{run_task["id"]}/artifacts',headers=agent,json={'file_name':'result.bin','sha256':digest,'content_base64':encoded})
            duplicate=c.post(f'/api/v1/agents/tasks/{run_task["id"]}/artifacts',headers=agent,json={'file_name':'result.bin','sha256':digest,'content_base64':encoded})
            assert uploaded.status_code==201 and duplicate.status_code==200 and duplicate.json()['id']==uploaded.json()['id']
            artifact=c.get(f'/api/v1/agents/tasks/{run_task["id"]}/artifacts',headers=agent).json()[0]
            downloaded=c.get(f'/api/v1/agents/tasks/{run_task["id"]}/artifacts/{artifact["id"]}',headers=agent).json()
            assert base64.b64decode(downloaded['content_base64'])==payload and downloaded['sha256']==digest
            assert c.post(f'/api/v1/agents/tasks/{run_task["id"]}/submit',headers=agent,json={'evidence':{}}).status_code==422
            assert c.post(f'/api/v1/agents/tasks/{run_task["id"]}/fail',headers=agent,json={'reason':'controlled failure'}).json()['status']=='FAILED'
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
