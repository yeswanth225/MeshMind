from uuid import uuid4
from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base,get_db
from app.main import app
from app.config import settings
import app.api.agent as agent_api

def test_agent_stream_auth_events_and_presence(monkeypatch):
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session=sessionmaker(bind=engine)
    def override():
        with Session() as db:yield db
    app.dependency_overrides[get_db]=override
    monkeypatch.setattr(agent_api,'SessionLocal',Session)
    settings.jwt_secret='testing-secret-must-be-at-least-32-characters'
    try:
        with TestClient(app) as c:
            def account(email):
                c.post('/api/v1/auth/register',json={'email':email,'password':'long-secure-password'})
                token=c.post('/api/v1/auth/login',json={'email':email,'password':'long-secure-password'}).json()['access_token']
                h={'Authorization':f'Bearer {token}'}
                return token,h,c.get('/api/v1/auth/me',headers=h).json()['id']
            host_token,host,host_id=account('agenthost@example.com')
            dev_token,dev,dev_id=account('agentdev@example.com')
            outsider_token,_,_=account('agentother@example.com')
            url='https://github.com/acme/agent'
            project=c.post('/api/v1/projects',headers=host,json={'name':'Agent','repository_url':url}).json()['id']
            c.post(f'/api/v1/projects/{project}/members',headers=host,json={'email':'agentdev@example.com'})
            device=c.post('/api/v1/devices/register',headers=dev,json={'project_id':project,'device_name':'Laptop','operating_system':'Linux','agent_version':'0.1'}).json()['id']
            assert c.get('/api/v1/agents/project',headers=dev).status_code==401
            assert c.get('/api/v1/devices',headers=host).json()[0]['connection_status']=='OFFLINE'
            enrolled=c.post(f'/api/v1/devices/{device}/enroll',headers=dev).json()['device_token']
            assert c.get('/api/v1/agents/project',headers={'Authorization':f'Bearer {enrolled}'}).json()['repository_url']==url
            path=f'/api/v1/projects/{project}/stream'
            with pytest.raises(WebSocketDisconnect):
                with c.websocket_connect(path) as bad:
                    bad.send_json({'type':'auth','token':'bad'})
                    bad.receive_json()
            with pytest.raises(WebSocketDisconnect):
                with c.websocket_connect(path) as bad:
                    bad.send_json({'type':'auth','token':outsider_token})
                    bad.receive_json()
            with c.websocket_connect(path) as member:
                member.send_json({'type':'auth','token':host_token});assert member.receive_json()['type']=='ready'
                with c.websocket_connect(path) as ws:
                    ws.send_json({'type':'auth','token':enrolled});assert ws.receive_json()['type']=='ready'
                    assert ws.receive_json()['type']=='demo.update'
                    assert member.receive_json()['type']=='demo.update'
                    assert c.get('/api/v1/devices',headers=host).json()[0]['connection_status']=='CONNECTED'
                    task=c.post(f'/api/v1/projects/{project}/tasks',headers=host,json={'title':'Agent notification'}).json()
                    assert ws.receive_json()=={'type':'task.updated','task_id':task['id']}
                    assert member.receive_json()=={'type':'task.updated','task_id':task['id']}
                    ws.send_json({'type':'heartbeat'});assert ws.receive_json()['type']=='heartbeat.ack'
                    workspace_id=str(uuid4())
                    def event(kind,metadata):return {'event_id':str(uuid4()),'event_type':kind,'project_id':project,'device_id':device,'user_id':dev_id,'timestamp':datetime.now(timezone.utc).isoformat(),'metadata':metadata}
                    invalid=event('workspace.status',{'workspace_id':workspace_id,'repository_url':'https://evil.example/repo','status':'READY'})
                    ws.send_json({'type':'event','event':invalid});assert ws.receive_json()['type']=='error'
                    registered=event('workspace.status',{'workspace_id':workspace_id,'repository_url':url,'status':'READY','branch':'main'})
                    ws.send_json({'type':'event','event':registered});assert ws.receive_json()['type']=='ack'
                    assert ws.receive_json()['type']=='event'
                    assert member.receive_json()['event']['event_type']=='workspace.status'
                    file_event=event('file.changed',{'workspace_id':workspace_id,'path':'src/main.ts','change_type':'modified','branch':'main'})
                    ws.send_json({'type':'event','event':file_event});assert ws.receive_json()['type']=='ack'
                    assert ws.receive_json()['type']=='event'
                    assert member.receive_json()['event']['event_id']==file_event['event_id']
                    ws.send_json({'type':'event','event':file_event});duplicate=ws.receive_json();assert duplicate['duplicate'] is True
                    rejected=event('file.changed',{'workspace_id':workspace_id,'content':'secret'})
                    ws.send_json({'type':'event','event':rejected});assert ws.receive_json()['type']=='error'
                    assert len(c.get(f'/api/v1/projects/{project}/events',headers=host).json())==2
                    assert c.get(f'/api/v1/projects/{project}/workspaces',headers=host).json()[0]['branch']=='main'
                assert c.get('/api/v1/devices',headers=host).json()[0]['connection_status']=='OFFLINE'
            with Session() as db:
                row=db.get(agent_api.Device,device)
                row.connection_status='CONNECTED'
                db.commit()
            assert c.get('/api/v1/devices',headers=host).json()[0]['connection_status']=='OFFLINE'
            with Session() as db:
                row=db.get(agent_api.Device,device)
                row.credential_expires_at=datetime(2000,1,1,tzinfo=timezone.utc)
                db.commit()
            assert c.get('/api/v1/devices',headers=host).json()[0]['connection_status']=='UNAVAILABLE'
            assert c.get('/api/v1/agents/project',headers={'Authorization':f'Bearer {enrolled}'}).status_code==401
            with pytest.raises(WebSocketDisconnect):
                with c.websocket_connect(path) as expired:
                    expired.send_json({'type':'auth','token':enrolled})
                    expired.receive_json()
            assert c.post(f'/api/v1/devices/{device}/deactivate',headers=host).status_code==204
            assert c.get('/api/v1/agents/project',headers={'Authorization':f'Bearer {enrolled}'}).status_code==401
    finally:
        app.dependency_overrides.clear();engine.dispose()

def test_one_time_agent_setup_code_enrolls_device_once_and_rotates_offline_identity(monkeypatch):
    from datetime import timedelta
    from app.models import AgentEnrollmentCode,Device,utcnow
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine);Session=sessionmaker(bind=engine)
    def override():
        with Session() as db:yield db
    app.dependency_overrides[get_db]=override;monkeypatch.setattr(agent_api,'SessionLocal',Session)
    settings.jwt_secret='testing-secret-must-be-at-least-32-characters'
    try:
        with TestClient(app) as c:
            def account(email):
                assert c.post('/api/v1/auth/register',json={'email':email,'password':'long-secure-password'}).status_code==201
                token=c.post('/api/v1/auth/login',json={'email':email,'password':'long-secure-password'}).json()['access_token']
                return token,{'Authorization':f'Bearer {token}'}
            _,host_h=account('code-host@example.com');_,member_h=account('code-member@example.com');_,outsider_h=account('code-outsider@example.com')
            project=c.post('/api/v1/projects',headers=host_h,json={'name':'Enrollment','repository_url':'https://github.com/acme/enrollment'}).json()['id']
            c.post(f'/api/v1/projects/{project}/members',headers=host_h,json={'email':'code-member@example.com'})
            assert c.post(f'/api/v1/projects/{project}/agent-enrollment-codes',headers=outsider_h,json={}).status_code==404
            first=c.post(f'/api/v1/projects/{project}/agent-enrollment-codes',headers=member_h,json={}).json()
            second=c.post(f'/api/v1/projects/{project}/agent-enrollment-codes',headers=member_h,json={}).json()
            assert first['code']!=second['code']
            with Session() as db:
                rows=db.query(AgentEnrollmentCode).all()
                assert len(rows)==2 and all(row.code_hash not in {first['code'],second['code']} for row in rows)
            body={'device_name':'Worker Laptop','operating_system':'Windows 11','agent_version':'0.1.0'}
            assert c.post('/api/v1/agents/enrollment/redeem',json={**body,'code':first['code']}).status_code==401
            enrolled=c.post('/api/v1/agents/enrollment/redeem',json={**body,'code':second['code']})
            assert enrolled.status_code==200,enrolled.text
            credential=enrolled.json();device_id=credential['device_id'];device_auth={'Authorization':f"Bearer {credential['device_token']}"}
            assert c.get('/api/v1/agents/project',headers=device_auth).status_code==200
            listed=c.get(f'/api/v1/devices?project_id={project}',headers=member_h).json()
            assert len(listed)==1 and listed[0]['id']==device_id
            assert listed[0]['agent_enrollment_status']=='ENROLLED' and listed[0]['connection_status']=='OFFLINE' and listed[0]['worker_status']=='DISCONNECTED'
            assert c.post('/api/v1/agents/enrollment/redeem',json={**body,'code':second['code']}).status_code==401
            third=c.post(f'/api/v1/projects/{project}/agent-enrollment-codes',headers=member_h,json={}).json()
            renewed=c.post('/api/v1/agents/enrollment/redeem',json={**body,'code':third['code']})
            assert renewed.status_code==200 and renewed.json()['device_id']==device_id
            assert c.get('/api/v1/agents/project',headers=device_auth).status_code==401
            member_id=c.get('/api/v1/auth/me',headers=member_h).json()['id']
            with Session() as db:
                assert db.query(Device).filter_by(project_id=project,user_id=member_id).count()==1
                code_row=db.query(AgentEnrollmentCode).filter_by(code_hash=agent_api.token_hash(third['code'])).one()
                code_row.expires_at=utcnow()-timedelta(seconds=1);db.commit()
            assert c.post('/api/v1/agents/enrollment/redeem',json={**body,'code':third['code']}).status_code==401
    finally:
        app.dependency_overrides.clear();agent_api.hub.clients.clear();agent_api.hub.credentials.clear();engine.dispose()
