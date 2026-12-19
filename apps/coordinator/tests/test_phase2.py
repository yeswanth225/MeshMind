from datetime import timedelta
import jwt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app
from app.config import settings
from app.models import Device, utcnow

engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
Session = sessionmaker(bind=engine)

def test_phase2_flow():
    Base.metadata.create_all(engine)
    def db_override():
        with Session() as db: yield db
    app.dependency_overrides[get_db] = db_override
    settings.jwt_secret = 'testing-secret-must-be-at-least-32-characters'
    try:
        with TestClient(app) as c:
            assert c.get('/api/v1/projects').status_code == 401
            for email in ('host@example.com', 'dev@example.com'):
                assert c.post('/api/v1/auth/register', json={'email':email,'password':'long-secure-password'}).status_code == 201
            assert c.post('/api/v1/auth/login', json={'email':'host@example.com','password':'wrong'}).status_code == 401
            host = c.post('/api/v1/auth/login', json={'email':'host@example.com','password':'long-secure-password'}).json()['access_token']
            dev = c.post('/api/v1/auth/login', json={'email':'dev@example.com','password':'long-secure-password'}).json()['access_token']
            h = {'Authorization':f'Bearer {host}'}; d = {'Authorization':f'Bearer {dev}'}
            expired = jwt.encode({'sub':'x','jti':'x','exp':utcnow()-timedelta(seconds=1)}, settings.jwt_secret, algorithm='HS256')
            assert c.get('/api/v1/auth/me', headers={'Authorization':f'Bearer {expired}'}).status_code == 401
            assert c.get('/api/v1/auth/me', headers={'Authorization':'Bearer invalid'}).status_code == 401
            result = c.post('/api/v1/projects', headers=h, json={'name':'Project','repository_url':'https://github.com/acme/project'})
            assert result.status_code == 201, result.text
            pid = result.json()['id']
            assert c.get(f'/api/v1/projects/{pid}', headers=d).status_code == 404
            assert c.post(f'/api/v1/projects/{pid}/invitations', headers=d, json={}).status_code == 404
            created_invite = c.post(f'/api/v1/projects/{pid}/invitations', headers=h, json={}).json()
            code = created_invite['code']
            preview=c.get(f'/api/v1/invitations/{code}')
            assert preview.status_code == 200
            assert preview.json()['host_name']=='host'
            assert preview.json()['coordinator_url']=='http://testserver'
            assert set(preview.json())=={'project_id','project_name','host_name','coordinator_url','role','expires_at'}
            assert c.get(f'/api/v1/projects/{pid}/invitations',headers=h).json()[0]['status']=='ACTIVE'
            assert c.post('/api/v1/invitations/join', headers=d, json={'code':code}).status_code == 200
            assert c.post('/api/v1/invitations/join', headers=d, json={'code':code}).status_code == 404
            assert c.get(f'/api/v1/projects/{pid}/invitations',headers=h).json()[0]['status']=='USED'
            revoke=c.post(f'/api/v1/projects/{pid}/invitations',headers=h,json={}).json()
            assert c.delete(f"/api/v1/projects/{pid}/invitations/{revoke['id']}",headers=h).status_code==204
            assert c.get(f"/api/v1/invitations/{revoke['code']}").status_code==404
            assert len(c.get(f'/api/v1/projects/{pid}/members', headers=h).json()) == 2
            assert c.patch(f'/api/v1/projects/{pid}', headers=d, json={'name':'No'}).status_code == 403
            assert c.post('/api/v1/devices/register', headers=d, json={'project_id':pid,'device_name':'Laptop','operating_system':'Linux','agent_version':'0.1'}).status_code == 201
            device = c.get('/api/v1/devices', headers=d).json()[0]
            assert device['connection_status'] == 'OFFLINE'
            assert c.post('/api/v1/devices/register', headers=d, json={'project_id':pid,'device_name':'Laptop','operating_system':'Linux','agent_version':'0.1'}).status_code == 409
            with Session() as db:
                row = db.get(Device, device['id']); row.last_seen_at = utcnow()-timedelta(minutes=3); db.commit()
            assert c.get('/api/v1/devices', headers=d).json()[0]['connection_status'] == 'OFFLINE'
            assert c.post('/api/v1/devices/heartbeat', headers=d, json={'device_id':device['id']}).json()['connection_status'] == 'OFFLINE'
            assert c.post('/api/v1/auth/logout', headers=d).status_code == 204
            assert c.get('/api/v1/auth/me', headers=d).status_code == 401
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
