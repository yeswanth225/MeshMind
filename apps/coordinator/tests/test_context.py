from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app
from app.config import settings

def test_context_and_contract_versions():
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
                assert c.post('/api/v1/auth/register',json={'email':email,'password':'a-long-secure-password'}).status_code == 201
                token = c.post('/api/v1/auth/login',json={'email':email,'password':'a-long-secure-password'}).json()['access_token']
                return {'Authorization':f'Bearer {token}'}
            host, dev, outsider = user('ctxhost@example.com'), user('ctxdev@example.com'), user('other@example.com')
            pid = c.post('/api/v1/projects',headers=host,json={'name':'One','repository_url':'https://github.com/acme/one'}).json()['id']
            other = c.post('/api/v1/projects',headers=outsider,json={'name':'Two','repository_url':'https://github.com/acme/two'}).json()['id']
            c.post(f'/api/v1/projects/{pid}/members',headers=host,json={'email':'ctxdev@example.com'})
            root = f'/api/v1/projects/{pid}'
            draft = c.post(root+'/contexts',headers=dev,json={'context_type':'ARCHITECTURE','title':'Architecture','content':'First'}); assert draft.status_code == 201, draft.text
            first = draft.json()['id']
            assert c.get(root+f'/contexts/{first}',headers=outsider).status_code == 404
            assert c.get(root+f'/contexts/{first}',headers=host).status_code == 200
            assert c.get(root+f'/contexts/{first}',headers=dev).status_code == 404
            assert c.post(root+f'/contexts/{first}/approve',headers=dev).status_code == 403
            assert c.post(root+f'/contexts/{first}/approve',headers=host).status_code == 200
            assert c.post(root+f'/contexts/{first}/publish',headers=host).status_code == 200
            assert c.get(root+'/contexts?published_only=true',headers=dev).json()[0]['content'] == 'First'
            second = c.post(root+f'/contexts/{first}/versions',headers=dev,json={'title':'Architecture','content':'Second'}); assert second.status_code == 201, second.text
            second_id = second.json()['id']
            assert second.json()['version'] == 2
            assert c.get(root+f'/contexts/{second_id}',headers=dev).status_code == 404
            assert len(c.get(root+f'/contexts/{first}/versions',headers=dev).json()) == 1
            assert c.get(root+f'/contexts/{first}/compare/{second_id}',headers=host).json()['changed_fields']['content'] == {'from':'First','to':'Second'}
            assert c.post(root+f'/contexts/{second_id}/reject',headers=host).status_code == 200
            third = c.post(root+f'/contexts/{second_id}/versions',headers=dev,json={'title':'Architecture','content':'Third'}).json()['id']
            c.post(root+f'/contexts/{third}/approve',headers=host)
            c.post(root+f'/contexts/{third}/publish',headers=host)
            assert c.get(root+f'/contexts/{first}',headers=dev).json()['is_outdated'] is True
            assert c.get(f'/api/v1/projects/{other}/contexts',headers=outsider).json() == []
            invalid = c.post(root+'/contracts',headers=host,json={'name':'Bad','endpoint':'/bad','method':'GET','response_schema':{'type':'nonsense'}})
            assert invalid.status_code == 422
            contract = {'name':'Widgets','endpoint':'/widgets','method':'GET','response_schema':{'type':'object','properties':{'ok':{'type':'boolean'}},'required':['ok']}}
            result = c.post(root+'/contracts',headers=dev,json=contract); assert result.status_code == 201, result.text
            cid = result.json()['id']
            assert c.get(root+'/contracts/approved',headers=dev).json() == []
            assert c.post(root+f'/contracts/{cid}/approve',headers=host).status_code == 200
            assert c.post(root+f'/contracts/{cid}/publish',headers=host).status_code == 200
            assert c.get(root+'/contracts/approved',headers=dev).json()[0]['id'] == cid
            spec = c.get(root+'/contracts/openapi',headers=dev).json()
            assert spec['openapi'] == '3.1.0'
            assert spec['paths']['/widgets']['get']['responses']['200']['content']['application/json']['schema'] == contract['response_schema']
            assert c.put(root+f'/contracts/{cid}/mock',headers=host,json={'response_body':{'ok':'wrong'},'enabled':True}).status_code == 422
            mock = c.put(root+f'/contracts/{cid}/mock',headers=host,json={'response_body':{'ok':True},'enabled':True})
            assert mock.status_code == 200 and mock.json()['label'] == 'MOCK_DATA'
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
