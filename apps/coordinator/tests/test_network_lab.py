from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base,get_db
from app.main import app
from app.config import settings
from app.models import AgentWorkspace
from app.api import agent as agent_api

def test_network_message_job_and_disconnect(monkeypatch):
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine);Session=sessionmaker(bind=engine)
    def override():
        with Session() as db: yield db
    app.dependency_overrides[get_db]=override
    monkeypatch.setattr(agent_api,'SessionLocal',Session)
    settings.jwt_secret='network-lab-test-secret-at-least-32-characters'
    try:
        with TestClient(app) as client:
            email='network-test@example.com';password='long-secure-password'
            assert client.post('/api/v1/auth/register',json={'email':email,'password':password}).status_code==201
            token=client.post('/api/v1/auth/login',json={'email':email,'password':password}).json()['access_token']
            host={'Authorization':f'Bearer {token}'}
            project=client.post('/api/v1/projects',headers=host,json={'name':'Network','repository_url':'https://github.com/acme/network'}).json()['id']
            device=client.post('/api/v1/devices/register',headers=host,json={'project_id':project,'device_name':'Worker','operating_system':'Linux','agent_version':'1'}).json()['id']
            credential=client.post(f'/api/v1/devices/{device}/enroll',headers=host).json()['device_token']
            workspace=str(uuid4())
            with Session() as db:
                db.add(AgentWorkspace(project_id=project,device_id=device,workspace_id=workspace,repository_url='https://github.com/acme/network',status='READY'));db.commit()
            prefix=f'/api/v1/projects/{project}/network-lab'
            assert client.post(prefix+'/messages',headers=host,json={'device_id':device,'content':'Hello'}).status_code==409
            with client.websocket_connect(f'/api/v1/projects/{project}/stream') as ws:
                ws.send_json({'type':'auth','token':credential})
                assert ws.receive_json()['type']=='ready'
                assert ws.receive_json()['type']=='demo.update'
                message=client.post(prefix+'/messages',headers=host,json={'device_id':device,'content':'Hello'})
                assert message.status_code==201
                command=ws.receive_json();assert command['type']=='demo.message' and command['content']=='Hello'
                ws.send_json({'type':'demo.message.reply','message_id':command['message_id'],'response':'Received'})
                assert ws.receive_json()['type']=='demo.update'
                overview=client.get(prefix,headers=host).json()
                assert overview['messages'][0]['status']=='ACKNOWLEDGED'
                assert overview['messages'][0]['latency_ms']>=0
                job=client.post(prefix+'/jobs',headers=host)
                assert job.status_code==201
                batch=ws.receive_json();assert batch['type']=='demo.batch' and len(batch['image_names'])==10
                ws.send_json({'type':'demo.batch.started','batch_id':batch['batch_id']})
                assert ws.receive_json()['type']=='demo.update'
                ws.send_json({'type':'demo.batch.result','batch_id':batch['batch_id'],'status':'COMPLETED','results':[{'name':name,'width':9,'height':7,'size_bytes':74} for name in batch['image_names']]})
                assert ws.receive_json()['type']=='demo.update'
                assert client.get(prefix,headers=host).json()['jobs'][0]['status']=='COMPLETED'
                pending=client.post(prefix+'/jobs',headers=host)
                assert pending.status_code==201
                assert ws.receive_json()['type']=='demo.batch'
            latest=client.get(prefix,headers=host).json()['jobs'][0]
            assert latest['status']=='INTERRUPTED' and latest['batches'][0]['status']=='INTERRUPTED'
    finally:
        app.dependency_overrides.clear()
        agent_api.hub.clients.clear()
