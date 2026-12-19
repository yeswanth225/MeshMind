from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base,get_db
from app.main import app
from app.config import settings
from app.api import agent as agent_api
from app.api.browser_demo import EXPECTED_CHECKSUM
from app.models import Invitation,utcnow
from datetime import timedelta
from hashlib import sha256

def test_one_use_browser_invite_and_computation(monkeypatch):
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine);Session=sessionmaker(bind=engine)
    def override():
        with Session() as db: yield db
    app.dependency_overrides[get_db]=override
    monkeypatch.setattr(agent_api,'SessionLocal',Session)
    settings.jwt_secret='browser-demo-test-secret-at-least-32-characters'
    try:
        with TestClient(app) as client:
            client.post('/api/v1/auth/register',json={'email':'browser-host@example.com','password':'long-secure-password'})
            token=client.post('/api/v1/auth/login',json={'email':'browser-host@example.com','password':'long-secure-password'}).json()['access_token']
            host={'Authorization':f'Bearer {token}'}
            project=client.post('/api/v1/projects',headers=host,json={'name':'Demo','repository_url':'https://github.com/acme/demo'}).json()['id']
            code=client.post(f'/api/v1/projects/{project}/browser-invites',headers=host).json()['code']
            assert client.get(f'/api/v1/browser-invites/{code}').json()['project_name']=='Demo'
            assert client.post('/api/v1/invitations/join',headers=host,json={'code':code}).status_code==404
            joined=client.post(f'/api/v1/browser-invites/{code}/join',json={'email':'different@example.com','device_name':'Laptop 2'})
            assert joined.status_code==201
            guest=joined.json()
            assert client.post(f'/api/v1/browser-invites/{code}/join',json={'email':'another@example.com','device_name':'Laptop 3'}).status_code==404
            assert client.get(f'/api/v1/browser-invites/{code}').status_code==404
            expired=client.post(f'/api/v1/projects/{project}/browser-invites',headers=host).json()['code']
            with Session() as db:
                row=db.query(Invitation).filter(Invitation.code_hash==sha256(expired.encode()).hexdigest()).one()
                row.expires_at=utcnow()-timedelta(seconds=1);db.commit()
            assert client.get(f'/api/v1/browser-invites/{expired}').status_code==404
            assert client.post(f'/api/v1/projects/{project}/browser-tasks',headers=host,json={'device_id':guest['device_id']}).status_code==409
            with client.websocket_connect(f'/api/v1/projects/{project}/stream') as ws:
                ws.send_json({'type':'auth','token':guest['device_token']})
                assert ws.receive_json()['type']=='ready'
                assert ws.receive_json()['type']=='demo.update'
                summary=client.get(f'/api/v1/projects/{project}/browser-demo',headers=host).json()
                assert summary['devices'][0]['connection_status']=='CONNECTED' and summary['devices'][0]['email']=='different@example.com'
                assigned=client.post(f'/api/v1/projects/{project}/browser-tasks',headers=host,json={'device_id':guest['device_id']})
                assert assigned.status_code==201
                frame=ws.receive_json();assert frame['type']=='browser.task' and frame['count']==100
                assert ws.receive_json()['type']=='demo.update'
                ws.send_json({'type':'browser.task.progress','task_id':frame['task_id'],'processed_count':100})
                assert ws.receive_json()['type']=='demo.update'
                ws.send_json({'type':'browser.task.result','task_id':frame['task_id'],'checksum':EXPECTED_CHECKSUM})
                assert ws.receive_json()['type']=='demo.update'
                task=client.get(f'/api/v1/projects/{project}/browser-demo',headers=host).json()['tasks'][0]
                assert task['status']=='COMPLETED' and task['result_checksum']==EXPECTED_CHECKSUM
            summary=client.get(f'/api/v1/projects/{project}/browser-demo',headers=host).json()
            assert summary['devices'][0]['connection_status']=='OFFLINE'
    finally:
        app.dependency_overrides.clear();agent_api.hub.clients.clear()
