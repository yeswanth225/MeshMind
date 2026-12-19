from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app
from app.config import settings

def test_prompt_generation_with_approved_context():
    engine = create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    def override():
        with Session() as db: yield db
    app.dependency_overrides[get_db] = override
    settings.jwt_secret = 'testing-secret-must-be-at-least-32-characters'
    try:
        with TestClient(app) as c:
            def user(email):
                c.post('/api/v1/auth/register',json={'email':email,'password':'a-long-secure-password'})
                token = c.post('/api/v1/auth/login',json={'email':email,'password':'a-long-secure-password'}).json()['access_token']
                headers={'Authorization':f'Bearer {token}'}
                return headers,c.get('/api/v1/auth/me',headers=headers).json()['id']
            host,hid=user('phost@example.com'); dev,did=user('pdev@example.com'); stranger,_=user('stranger@example.com')
            pid=c.post('/api/v1/projects',headers=host,json={'name':'Prompt project','description':'Important product','technology_stack':'Python, React','repository_url':'https://github.com/example/prompt'}).json()['id']
            c.post(f'/api/v1/projects/{pid}/members',headers=host,json={'email':'pdev@example.com'})
            root=f'/api/v1/projects/{pid}'
            def publish_context(kind,title,content,affected=None):
                data={'context_type':kind,'title':title,'content':content,'affected_modules':affected or []}
                row=c.post(root+'/contexts',headers=host,json=data).json()
                c.post(root+f'/contexts/{row["id"]}/approve',headers=host)
                c.post(root+f'/contexts/{row["id"]}/publish',headers=host)
                return row
            architecture=publish_context('ARCHITECTURE','Architecture','Use service modules.\nAPI_KEY: private-value')
            publish_context('CODING_STANDARDS','Rules','Use type hints.')
            publish_context('DATABASE_SCHEMA','Shared types','{"type":"object"}', ['auth'])
            hidden=c.post(root+'/contexts',headers=host,json={'context_type':'SECURITY_RULES','title':'Unapproved','content':'Draft only'}).json()
            contract=c.post(root+'/contracts',headers=host,json={'name':'Login','endpoint':'/login','method':'POST','request_schema':{'type':'object'},'response_schema':{'type':'object'},'affected_modules':['auth']}).json()
            c.post(root+f'/contracts/{contract["id"]}/approve',headers=host)
            c.post(root+f'/contracts/{contract["id"]}/publish',headers=host)
            first=c.post(root+'/tasks',headers=host,json={'title':'Foundation','target_module':'auth','allowed_files':['src/auth.py']}).json()
            second=c.post(root+'/tasks',headers=host,json={'title':'Implement login','description':'Make login work','target_module':'auth','allowed_files':['src/auth.py'],'restricted_files':['.env'],'acceptance_criteria':['Valid login works'],'testing_requirements':['Run auth tests'],'expected_output':'Login endpoint'}).json()
            c.post(f'/api/v1/tasks/{first["id"]}/assign',headers=host,json={'user_id':hid})
            c.post(f'/api/v1/tasks/{second["id"]}/assign',headers=host,json={'user_id':did})
            c.post(f'/api/v1/tasks/{second["id"]}/dependencies',headers=host,json={'depends_on_id':first['id']})
            route=f'/api/v1/tasks/{second["id"]}'
            assert c.post(route+'/generate-prompt',headers=stranger,json={}).status_code == 404
            generated=c.post(route+'/generate-prompt',headers=dev,json={})
            assert generated.status_code == 200,generated.text
            row=generated.json(); prompt=row['content']
            assert 'Implement login' in prompt and 'Prompt project' in prompt
            assert 'Use service modules' in prompt and 'Use type hints' in prompt
            assert 'src/auth.py' in prompt and '.env' in prompt
            assert first['id'] in prompt and 'Foundation' in prompt
            assert 'Login' in prompt and '/login' in prompt
            assert 'File ownership' in prompt and 'phost@example.com' in prompt
            assert 'private-value' not in prompt and 'Unapproved' not in prompt
            assert architecture['id'] in [x['id'] for x in row['context_versions']]
            assert contract['id'] in [x['id'] for x in row['contract_versions']]
            assert hidden['id'] not in [x['id'] for x in row['context_versions']]
            repeated=c.post(route+'/generate-prompt',headers=dev,json={}).json()
            assert repeated['id']==row['id'] and repeated['content']==prompt
            assert c.get(route+'/prompt',headers=dev).json()['id']==row['id']
            edited=c.post(route+'/prompt/save',headers=dev,json={'source_snapshot_id':row['id'],'content':prompt+'\nExtra instructions'}).json()
            assert edited['edited'] and edited['version']==2
            regenerated=c.post(route+'/generate-prompt',headers=dev,json={'regenerate':True}).json()
            assert regenerated['version']==3 and not regenerated['edited']
            assert len(c.get(route+'/prompt/history',headers=dev).json())==3
            assert c.get(route+f'/prompt/history/{row["id"]}',headers=dev).json()['content']==prompt
            preview=c.post(route+'/prompt/preview',headers=dev,json={}).json()
            assert preview['content']==regenerated['content']
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
