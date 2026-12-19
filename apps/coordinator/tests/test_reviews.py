from uuid import uuid4
from datetime import datetime,timezone
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base,get_db
from app.main import app
from app.config import settings
from app.models import AgentWorkspace

def test_review_feedback_approval_and_one_use_integration():
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine);Session=sessionmaker(bind=engine)
    def override():
        with Session() as db: yield db
    app.dependency_overrides[get_db]=override
    settings.jwt_secret='review-regression-secret-at-least-32-characters'
    try:
        with TestClient(app) as client:
            def account(email):
                assert client.post('/api/v1/auth/register',json={'email':email,'password':'long-secure-password'}).status_code==201
                token=client.post('/api/v1/auth/login',json={'email':email,'password':'long-secure-password'}).json()['access_token']
                return {'Authorization':f'Bearer {token}'},client.get('/api/v1/auth/me',headers={'Authorization':f'Bearer {token}'}).json()['id']
            host,_=account('review-host@example.com');dev,dev_id=account('review-dev@example.com')
            project=client.post('/api/v1/projects',headers=host,json={'name':'Review','repository_url':'https://github.com/acme/review'}).json()['id']
            client.post(f'/api/v1/projects/{project}/members',headers=host,json={'email':'review-dev@example.com'})
            task=client.post(f'/api/v1/projects/{project}/tasks',headers=host,json={'title':'Review task','branch_name':'feature/review'}).json()['id']
            device=client.post('/api/v1/devices/register',headers=dev,json={'project_id':project,'device_name':'D','operating_system':'Linux','agent_version':'1'}).json()['id']
            assert client.post(f'/api/v1/tasks/{task}/assign',headers=host,json={'user_id':dev_id,'device_id':device}).json()['status']=='PENDING_ACCEPTANCE'
            credential=client.post(f'/api/v1/devices/{device}/enroll',headers=dev).json()['device_token']
            agent={'Authorization':f'Bearer {credential}'};workspace=str(uuid4())
            assert client.post(f'/api/v1/agents/tasks/{task}/accept',headers=agent).json()['status']=='ACCEPTED'
            assert client.post(f'/api/v1/agents/tasks/{task}/start',headers=agent).json()['status']=='IN_PROGRESS'
            with Session() as db:
                db.add(AgentWorkspace(project_id=project,device_id=device,workspace_id=workspace,repository_url='https://github.com/acme/review'));db.commit()
            report={'device_id':device,'branch':'feature/review','remote':'https://github.com/acme/review','upstream':None,'ahead':0,'behind':0,'changed_files':[],
                'commits':[],'clean':True,'collected_at':datetime.now(timezone.utc).isoformat()}
            assert client.post('/api/v1/agents/git-report',headers=agent,json=report).status_code==201
            body={'task_id':task,'workspace_id':workspace,'branch':'feature/review','head_sha':'a'*40,'changed_files':['demo.js'],'commits':[{'sha':'a'*40,'subject':'Change','author':'Dev','committed_at':datetime.now(timezone.utc).isoformat()}]}
            first=client.post('/api/v1/agents/reviews/submit',headers=agent,json=body)
            assert first.status_code==201
            first_id=first.json()['id']
            assert client.post(f'/api/v1/reviews/{first_id}/decision',headers=dev,json={'decision':'APPROVED'}).status_code==403
            assert client.post(f'/api/v1/reviews/{first_id}/comments',headers=host,json={'body':'Please clarify','file_path':'demo.js'}).status_code==201
            assert client.post(f'/api/v1/reviews/{first_id}/decision',headers=host,json={'decision':'CHANGES_REQUESTED'}).status_code==200
            assert client.get(f'/api/v1/tasks/{task}',headers=dev).json()['status']=='IN_PROGRESS'
            feedback=client.get(f'/api/v1/reviews/{first_id}',headers=dev).json()
            assert feedback['status']=='CHANGES_REQUESTED' and feedback['comments'][0]['body']=='Please clarify'
            body['head_sha']='b'*40
            second=client.post('/api/v1/agents/reviews/submit',headers=agent,json=body)
            assert second.status_code==201
            review_id=second.json()['id']
            assert client.post(f'/api/v1/reviews/{review_id}/decision',headers=host,json={'decision':'APPROVED'}).status_code==200
            assert client.post(f'/api/v1/reviews/{review_id}/authorize-integration',headers=dev).status_code==403
            auth=client.post(f'/api/v1/reviews/{review_id}/authorize-integration',headers=host)
            assert auth.status_code==201
            auth_id=auth.json()['id']
            assert client.get(f'/api/v1/agents/integration-authorizations/{auth_id}',headers=agent).status_code==200
            completion=client.post(f'/api/v1/agents/integration-authorizations/{auth_id}/complete',headers=agent,json={'source_sha':'b'*40,'target_before_sha':'a'*40,'target_after_sha':'b'*40})
            assert completion.status_code==201
            assert client.post(f'/api/v1/agents/integration-authorizations/{auth_id}/complete',headers=agent,json={'source_sha':'b'*40,'target_before_sha':'a'*40,'target_after_sha':'b'*40}).status_code==409
            assert len(client.get(f'/api/v1/projects/{project}/integrations',headers=host).json())==1
    finally: app.dependency_overrides.clear()
