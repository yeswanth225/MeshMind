import base64,hashlib,struct,zlib
from contextlib import ExitStack
from datetime import timedelta
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import create_engine,select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base,get_db
from app.main import app
from app.config import settings
from app.models import DistributedWorkItem,DistributedWorkload,WorkloadArtifact,utcnow
from app.workload_service import recover_expired
from app.api import agent as agent_api

def chunk(kind,data):
    payload=kind+data
    return struct.pack('>I',len(data))+payload+struct.pack('>I',zlib.crc32(payload)&0xffffffff)

def png(width,height):
    raw=b''.join(b'\0'+bytes([15,40,80,255])*width for _ in range(height))
    header=struct.pack('>IIBBBBB',width,height,8,6,0,0,0)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',header)+chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b'')

def test_distributed_workload_two_worker_lifecycle_and_verified_aggregation(tmp_path,monkeypatch):
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine);Session=sessionmaker(bind=engine)
    def override():
        with Session() as db:yield db
    app.dependency_overrides[get_db]=override
    agent_api.hub.clients.clear();agent_api.hub.credentials.clear()
    monkeypatch.setattr(agent_api,'SessionLocal',Session)
    from app import main as main_app
    monkeypatch.setattr(main_app,'SessionLocal',Session)
    settings.jwt_secret='distributed-workload-test-secret-at-least-32-chars'
    try:
        with TestClient(app) as client,ExitStack() as stack:
            def account(email):
                assert client.post('/api/v1/auth/register',json={'email':email,'password':'long-secure-password'}).status_code==201
                token=client.post('/api/v1/auth/login',json={'email':email,'password':'long-secure-password'}).json()['access_token']
                headers={'Authorization':f'Bearer {token}'}
                return headers,client.get('/api/v1/auth/me',headers=headers).json()['id']
            host,host_id=account('workload-host@example.com');worker1,user1=account('workload-one@example.com');worker2,user2=account('workload-two@example.com')
            project=client.post('/api/v1/projects',headers=host,json={'name':'Image workers','repository_url':'https://github.com/acme/image-workers'}).json()['id']
            for email in ('workload-one@example.com','workload-two@example.com'):
                assert client.post(f'/api/v1/projects/{project}/members',headers=host,json={'email':email,'role':'DEVELOPER'}).status_code==201
            devices=[]
            for headers,name in ((worker1,'worker-one'),(worker2,'worker-two')):
                device=client.post('/api/v1/devices/register',headers=headers,json={'project_id':project,'device_name':name,'operating_system':'Windows','agent_version':'0.2'}).json()['id']
                token=client.post(f'/api/v1/devices/{device}/enroll',headers=headers).json()['device_token']
                devices.append((device,token))
            workload=client.post(f'/api/v1/projects/{project}/workloads',headers=host,json={'title':'Real PNG resize','batch_size':1,'max_concurrency':2,'max_width':4,'max_height':4})
            assert workload.status_code==201,workload.text
            workload_id=workload.json()['id'];fixture=Path('../../demo-dataset/images/image-01.png').resolve().read_bytes()
            fixture_sha=hashlib.sha256(fixture).hexdigest()
            for name in ('source-1.png','source-2.png','source-3.png'):
                result=client.post(f'/api/v1/workloads/{workload_id}/inputs',headers=host,json={'file_name':name,'sha256':fixture_sha,'content_base64':base64.b64encode(fixture).decode()})
                assert result.status_code==201,result.text
            assert client.post(f'/api/v1/workloads/{workload_id}/start',headers=host).json()['counts']['QUEUED']==3
            for device,token in devices:
                ws=stack.enter_context(client.websocket_connect(f'/api/v1/projects/{project}/stream'))
                ws.send_json({'type':'auth','token':token});assert ws.receive_json()['type']=='ready';assert ws.receive_json()['type']=='demo.update'
                profile=client.post('/api/v1/agents/workloads/capacity',headers={'Authorization':f'Bearer {token}'},json={'max_concurrency':1,'cpu_cores':4,'total_memory_bytes':8*1024**3,'available_memory_bytes':4*1024**3,'handler_ids':['image.resize.v1']})
                assert profile.status_code==200 and profile.json()['max_concurrency']==1
            claimed=[]
            for (device,token) in devices:
                result=client.post('/api/v1/agents/workloads/claim',headers={'Authorization':f'Bearer {token}'},json={})
                assert result.status_code==200,result.text
                assignment=result.json()['assignment'];assert assignment['status']=='ASSIGNED'
                claimed.append((device,token,assignment))
            assert claimed[0][2]['id']!=claimed[1][2]['id']
            assigned_devices={entry['assigned_device_id'] for entry in client.get(f'/api/v1/workloads/{workload_id}',headers=host).json()['items'] if entry['status']=='ASSIGNED'}
            assert assigned_devices=={devices[0][0],devices[1][0]}
            outputs=[]
            for device,token,assignment in claimed:
                auth={'Authorization':f'Bearer {token}'};item_id=assignment['id'];lease=assignment['lease_token']
                assert client.post(f'/api/v1/agents/work-items/{item_id}/accept',headers=auth,json={'lease_token':lease}).json()['status']=='ACCEPTED'
                assert client.post(f'/api/v1/agents/work-items/{item_id}/start',headers=auth,json={'lease_token':lease}).json()['status']=='RUNNING'
                source=assignment['inputs'][0]
                downloaded=client.get(f'/api/v1/agents/work-items/{item_id}/inputs/{source["id"]}',headers={**auth,'X-Work-Lease':lease})
                assert downloaded.status_code==200 and hashlib.sha256(base64.b64decode(downloaded.json()['content_base64'])).hexdigest()==source['sha256']
                output=png(4,3);out_sha=hashlib.sha256(output).hexdigest()
                body={'lease_token':lease,'input_artifact_id':source['id'],'sha256':out_sha,'content_base64':base64.b64encode(output).decode(),'input_width':9,'input_height':7,'output_width':4,'output_height':3,'processing_ms':1}
                assert client.post(f'/api/v1/agents/work-items/{item_id}/outputs',headers=auth,json={**body,'sha256':'0'*64}).status_code==422
                uploaded=client.post(f'/api/v1/agents/work-items/{item_id}/outputs',headers=auth,json=body)
                assert uploaded.status_code==201,uploaded.text
                repeated=client.post(f'/api/v1/agents/work-items/{item_id}/outputs',headers=auth,json=body)
                assert repeated.status_code==200 and repeated.json()['id']==uploaded.json()['id']
                assert client.post(f'/api/v1/agents/work-items/{item_id}/progress',headers=auth,json={'lease_token':lease,'completed_units':1,'detail':'One real output file uploaded'}).json()['completed_units']==1
                assert client.post(f'/api/v1/agents/work-items/{item_id}/complete',headers=auth,json={'lease_token':lease}).json()['status']=='COMPLETED'
                outputs.append(uploaded.json()['id'])
            # A worker that has completed its first batch dynamically claims the remaining queued batch.
            device,token=devices[0];auth={'Authorization':f'Bearer {token}'}
            extra=client.post('/api/v1/agents/workloads/claim',headers=auth,json={}).json()['assignment'];assert extra['id'] not in {x[2]['id'] for x in claimed}
            assert extra['status']=='ASSIGNED'
            assert client.post(f'/api/v1/agents/work-items/{extra["id"]}/accept',headers=auth,json={'lease_token':extra['lease_token']}).status_code==200
            assert client.post(f'/api/v1/agents/work-items/{extra["id"]}/start',headers=auth,json={'lease_token':extra['lease_token']}).status_code==200
            source=extra['inputs'][0];raw=png(4,3)
            body={'lease_token':extra['lease_token'],'input_artifact_id':source['id'],'sha256':hashlib.sha256(raw).hexdigest(),'content_base64':base64.b64encode(raw).decode(),'input_width':9,'input_height':7,'output_width':4,'output_height':3,'processing_ms':1}
            assert client.post(f'/api/v1/agents/work-items/{extra["id"]}/outputs',headers=auth,json=body).status_code==201
            assert client.post(f'/api/v1/agents/work-items/{extra["id"]}/complete',headers=auth,json={'lease_token':extra['lease_token']}).json()['status']=='COMPLETED'
            assert client.post(f'/api/v1/agents/work-items/{extra["id"]}/complete',headers=auth,json={'lease_token':extra['lease_token']}).status_code==200
            detail=client.get(f'/api/v1/workloads/{workload_id}',headers=host).json()
            assert detail['status']=='COMPLETED' and detail['counts']['COMPLETED']==3
            assert {worker['device_id'] for worker in detail['workers']}=={devices[0][0],devices[1][0]}
            assert len(detail['result_manifest'])==3 and all(row['verified'] for row in detail['result_manifest'])
            bundle=client.get(f'/api/v1/workloads/{workload_id}/result.zip',headers=host)
            assert bundle.status_code==200 and bundle.content[:2]==b'PK'
            assert client.get(f'/api/v1/workloads/{workload_id}/result.zip',headers=worker1).status_code==403
    finally:
        app.dependency_overrides.clear();agent_api.hub.clients.clear();agent_api.hub.credentials.clear();engine.dispose()

def test_expired_worker_lease_requeues_and_stale_token_is_rejected():
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool);Base.metadata.create_all(engine);Session=sessionmaker(bind=engine)
    try:
        from app.models import User,Project,Membership,Device,WorkerProfile
        with Session() as db:
            host=User(email='lease-host@example.com',password_hash='x');member=User(email='lease-dev@example.com',password_hash='x');db.add_all([host,member]);db.flush()
            project=Project(name='Lease',repository_url='https://github.com/acme/lease',owner_id=host.id);db.add(project);db.flush()
            db.add_all([Membership(project_id=project.id,user_id=host.id,role='HOST'),Membership(project_id=project.id,user_id=member.id,role='DEVELOPER')])
            device=Device(id='lease-device',user_id=member.id,project_id=project.id,device_name='Lease device',operating_system='Windows',agent_version='1',credential_hash='a'*64,connection_status='CONNECTED')
            db.add(device);db.flush();work=DistributedWorkload(project_id=project.id,created_by=host.id,title='lease',status='QUEUED',options={'max_width':2,'max_height':2});db.add(work);db.flush()
            item=DistributedWorkItem(workload_id=work.id,sequence=0,input_artifact_ids=[],status='RUNNING',assigned_device_id=device.id,assigned_user_id=member.id,lease_id='expired',lease_expires_at=utcnow()-timedelta(seconds=1),attempt_count=1,total_units=1)
            db.add(item);db.commit();item_id=item.id;work_id=work.id
        with Session() as db:
            assert recover_expired(db)==1
            row=db.get(DistributedWorkItem,item_id);assert row.status=='QUEUED' and row.assigned_device_id is None and row.lease_id is None
            work=db.get(DistributedWorkload,work_id);assert work.retry_count==1 and work.status=='QUEUED'
    finally:engine.dispose()

def test_workload_state_survives_database_engine_restart(tmp_path):
    database=(tmp_path/'phase11-persistence-check.sqlite').resolve()
    engine=create_engine(f'sqlite:///{database.as_posix()}');Base.metadata.create_all(engine);Session=sessionmaker(bind=engine)
    from app.models import User,Project,DistributedWorkload,DistributedWorkItem
    try:
        with Session() as db:
            user=User(email='persist-host@example.com',password_hash='x');db.add(user);db.flush()
            project=Project(name='Persist',repository_url='https://github.com/acme/persist',owner_id=user.id);db.add(project);db.flush()
            workload=DistributedWorkload(project_id=project.id,created_by=user.id,title='persist',status='QUEUED',options={'max_width':3,'max_height':3});db.add(workload);db.flush()
            item=DistributedWorkItem(workload_id=workload.id,sequence=0,input_artifact_ids=['input-id'],status='RUNNING',attempt_count=2,total_units=1,completed_units=0);db.add(item);db.commit();ids=(workload.id,item.id)
        engine.dispose();engine=create_engine(f'sqlite:///{database.as_posix()}');Session=sessionmaker(bind=engine)
        with Session() as db:
            assert db.get(DistributedWorkload,ids[0]).status=='QUEUED'
            assert db.get(DistributedWorkItem,ids[1]).attempt_count==2
    finally:
        engine.dispose()
        if database.exists():database.unlink()
