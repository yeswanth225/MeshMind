from datetime import timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.database import Base
from app.models import (User,Project,Device,AgentEvent,GitReport,FileOwnershipRule,Task,TaskDependency,ApiContract,utcnow)
from app.conflict_engine import (FileOverlapDetector,OwnershipViolationDetector,GitConflictDetector,
    ApiContractValidator,DependencyConflictDetector,ArchitectureRuleChecker,ConflictAnalyzer)
from app.models import ConflictRecord,ConflictStatusChange
from app.conflict_engine import ConflictReportService

def setup():
    engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return Session(engine)

def test_current_overlap_and_historical_exclusion():
    with setup() as db:
        now=utcnow(); users=[User(email=f'u{i}@example.com',password_hash='x') for i in range(2)]
        db.add_all(users);db.flush()
        project=Project(name='P',repository_url='https://github.com/acme/p',owner_id=users[0].id);db.add(project);db.flush()
        devices=[];events=[];reports=[]
        for i,user in enumerate(users):
            d=Device(user_id=user.id,project_id=project.id,device_name=f'd{i}',operating_system='Linux',agent_version='1');db.add(d);db.flush();devices.append(d)
            events.append(AgentEvent(event_id=f'event-{i}',event_type='file.changed',project_id=project.id,device_id=d.id,user_id=user.id,timestamp=now,received_at=now,metadata_json={'path':'src/a.ts','branch':f'feature/{i}'}))
            reports.append(GitReport(project_id=project.id,device_id=d.id,user_id=user.id,branch=f'feature/{i}',changed_files=['src/a.ts'],commits=[],clean=False,collected_at=now,received_at=now))
        db.add_all(events+reports);db.commit()
        assert len(FileOverlapDetector().check(events,reports))==1
        reports[0].clean=True
        assert FileOverlapDetector().check(events,reports)==[]
        reports[0].clean=False;events[0].received_at=now-timedelta(days=2)
        assert FileOverlapDetector().check(events,reports)==[]

def test_rule_contract_dependency_and_divergence():
    with setup() as db:
        u=User(email='u@example.com',password_hash='x');db.add(u);db.flush()
        p=Project(name='P',repository_url='https://github.com/acme/p',owner_id=u.id);db.add(p);db.flush()
        d=Device(user_id=u.id,project_id=p.id,device_name='d',operating_system='Linux',agent_version='1');db.add(d);db.flush()
        e=AgentEvent(event_id='e',event_type='file.changed',project_id=p.id,device_id=d.id,user_id=u.id,timestamp=utcnow(),metadata_json={'path':'src/a.ts','related_task_id':'t'})
        rule=FileOwnershipRule(project_id=p.id,pattern='src/*',ownership_type='RESTRICTED',created_by=u.id)
        assert OwnershipViolationDetector().check([e],[rule])[0]['conflict_type']=='OWNERSHIP_VIOLATION'
        r=GitReport(project_id=p.id,device_id=d.id,user_id=u.id,branch='feature/a',ahead=1,behind=2,changed_files=['src/a.ts'],commits=[],clean=False,collected_at=utcnow())
        assert len(GitConflictDetector().check([r],'main'))==2
        contract=ApiContract(project_id=p.id,name='test',endpoint='/x',method='POST',request_schema={'required':['id'],'properties':{'id':{'type':'string'}}},response_schema={'properties':{}},version=1,created_by=u.id)
        assert ApiContractValidator().check([contract],[{'path':'/x','method':'POST','request_schema':{'properties':{}},'response_schema':{}}])[0]['conflict_type']=='API_CONTRACT_MISMATCH'
        a=Task(project_id=p.id,title='A',status='READY',restricted_files=['src/*']);b=Task(project_id=p.id,title='B',status='BACKLOG');db.add_all([a,b]);db.flush()
        dep=TaskDependency(task_id=a.id,depends_on_id=b.id)
        assert DependencyConflictDetector().check([a,b],[dep],[])[0]['conflict_type']=='TASK_DEPENDENCY'
        e.metadata_json={'path':'src/a.ts','related_task_id':a.id}
        assert ArchitectureRuleChecker().check([e],[a,b],[])[0]['conflict_type']=='RESTRICTED_TASK_FILE'
        assert DependencyConflictDetector().check([],[],[{'branch':'a','dependencies':{'foo':'1'}},{'branch':'b','dependencies':{'foo':'2'}}])[0]['conflict_type']=='DEPENDENCY_VERSION'

def test_report_persistence_deduplicates_and_records_initial_status():
    with setup() as db:
        user=User(email='report@example.com',password_hash='x');db.add(user);db.flush()
        project=Project(name='P',repository_url='https://github.com/acme/p',owner_id=user.id);db.add(project);db.flush()
        data={'conflict_type':'FILE_OVERLAP','severity':'HIGH','title':'Overlap','description':'Two current edits',
              'affected_files':['a.ts'],'affected_tasks':[],'involved_members':[user.id], 'involved_devices':[],
              'evidence':{'confidence':'reported_current_dirty'},'suggested_resolution':'Review','requires_human_approval':True}
        assert ConflictReportService().sync(db,project.id,[data])==1
        assert ConflictReportService().sync(db,project.id,[data])==1
        rows=db.query(ConflictRecord).all();assert len(rows)==1
        assert rows[0].resolution_status=='OPEN'
        assert db.query(ConflictStatusChange).count()==1
