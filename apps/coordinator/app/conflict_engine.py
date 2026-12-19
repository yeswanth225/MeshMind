"""Deterministic coordination checks. Evidence is metadata, never source contents."""
import fnmatch
import hashlib
import json
from collections import defaultdict
from datetime import timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import (AgentEvent, ApiContract, ConflictRecord, ConflictStatusChange, FileOwnershipRule,
                     GitReport, ProjectContext, Task, TaskDependency, ValidationResult, utcnow)

ACTIVE_WINDOW = timedelta(minutes=30)

def finding(kind, severity, title, description, *, files=(), tasks=(), members=(), devices=(), evidence=None, resolution='', approval=False):
    return dict(conflict_type=kind, severity=severity, title=title, description=description,
                affected_files=sorted(set(files or ())), affected_tasks=sorted(set(tasks or ())),
                involved_members=sorted(set(members or ())), involved_devices=sorted(set(devices or ())),
                evidence=evidence or {}, suggested_resolution=resolution, requires_human_approval=approval)

class FileOverlapDetector:
    def check(self, events, reports):
        # An event alone is historical; an active, current dirty Git report corroborates it.
        now = utcnow()
        latest = {}
        for report in reports:
            key = (report.device_id, report.branch)
            if key not in latest or latest[key].collected_at < report.collected_at: latest[key] = report
        active = defaultdict(list)
        for event in events:
            if event.event_type != 'file.changed' or now - event.received_at.replace(tzinfo=timezone.utc) > ACTIVE_WINDOW: continue
            path = event.metadata_json.get('path')
            branch = event.metadata_json.get('branch')
            report = latest.get((event.device_id, branch))
            if not isinstance(path, str) or not report or report.clean or path not in report.changed_files: continue
            if now - report.received_at.replace(tzinfo=timezone.utc) > ACTIVE_WINDOW: continue
            active[path].append((event, report))
        result = []
        for path, items in active.items():
            unique = {e.user_id: (e,r) for e,r in items}
            if len(unique) < 2: continue
            events_for_path = [pair[0] for pair in unique.values()]
            result.append(finding('FILE_OVERLAP','HIGH',f'Concurrent edits: {path}',
                'Multiple members have current uncommitted changes to this file on their reported branches.',
                files=[path],tasks=[e.metadata_json.get('related_task_id') for e in events_for_path if e.metadata_json.get('related_task_id')],
                members=list(unique),devices=[e.device_id for e in events_for_path],
                evidence={'event_ids':[e.event_id for e in events_for_path], 'branches':[r.branch for _,r in unique.values()],
                          'device_branches':{e.device_id:r.branch for e,r in unique.values()},'confidence':'reported_current_dirty'},
                resolution='Coordinate edits, inspect diffs, and integrate through Git review.',approval=True))
        return result

class OwnershipViolationDetector:
    def check(self, events, rules):
        result=[]
        for event in events:
            if event.event_type != 'file.changed': continue
            path=event.metadata_json.get('path')
            if not isinstance(path,str): continue
            matches=sorted((r for r in rules if fnmatch.fnmatchcase(path,r.pattern)),key=lambda r:len(r.pattern),reverse=True)
            if not matches: continue
            rule=matches[0]
            violation=(rule.ownership_type in {'EXCLUSIVE','HOST_CONTROLLED'} and event.user_id != rule.owner_id) or rule.ownership_type == 'RESTRICTED'
            if not violation: continue
            result.append(finding('OWNERSHIP_VIOLATION','HIGH' if rule.ownership_type == 'RESTRICTED' else 'WARNING',f'Ownership rule: {path}',
                f'{path} was changed by {event.user_id}; assigned owner {rule.owner_id or "none"}; rule {rule.ownership_type}.',
                files=[path],tasks=[event.metadata_json.get('related_task_id')] if event.metadata_json.get('related_task_id') else [],
                members=[event.user_id]+([rule.owner_id] if rule.owner_id else []),devices=[event.device_id],
                evidence={'event_id':event.event_id,'rule_id':rule.id,'rule_pattern':rule.pattern,'ownership_type':rule.ownership_type,'confidence':'reported_change'},
                resolution='Ask the owner or host to review and coordinate the change.',approval=True))
        return result

class GitConflictDetector:
    def check(self, reports, default_branch, events=()):
        result=[]
        latest={}
        for r in reports:
            if r.device_id not in latest or latest[r.device_id].collected_at < r.collected_at: latest[r.device_id]=r
        for r in latest.values():
            if utcnow()-(r.received_at or r.collected_at).replace(tzinfo=timezone.utc)>ACTIVE_WINDOW: continue
            if r.behind > 0 and r.ahead > 0:
                result.append(finding('BRANCH_DIVERGENCE','WARNING',f'Diverged branch: {r.branch}',
                    f'Branch is {r.ahead} commits ahead and {r.behind} behind its upstream. Merge compatibility is unverified.',
                    files=r.changed_files,members=[r.user_id],devices=[r.device_id],
                    evidence={'git_report_id':r.id,'ahead':r.ahead,'behind':r.behind,'confidence':'git_divergence_only'},
                    resolution=f'Inspect {r.branch} against {default_branch} in an isolated workspace before integrating.'))
            if not r.clean and r.behind > 0:
                result.append(finding('DIRTY_BEHIND_BRANCH','WARNING',f'Uncommitted work on behind branch: {r.branch}',
                    'Local uncommitted files may be affected by integration.',files=r.changed_files,members=[r.user_id],devices=[r.device_id],
                    evidence={'git_report_id':r.id,'confidence':'reported_status'},resolution='Protect local changes before any Git integration.',approval=True))
        for e in events:
            if e.event_type!='git.merge-check' or not e.metadata_json.get('conflicted'): continue
            if utcnow()-e.received_at.replace(tzinfo=timezone.utc)>ACTIVE_WINDOW: continue
            result.append(finding('GIT_MERGE_CONFLICT','HIGH',f'Merge conflict: {e.metadata_json.get("branch")}',
                'A non-destructive local Git merge-tree check reported conflicts against the project target branch.',
                members=[e.user_id],devices=[e.device_id],evidence={'event_id':e.event_id,'summary':e.metadata_json.get('summary'),'confidence':'local_git_merge_tree'},
                resolution='Resolve in an isolated branch and review before merging.',approval=True))
        return result

class ApiContractValidator:
    def evaluate(self, contracts, inventories):
        """A report is a snapshot, not proof that a runtime endpoint behaves correctly."""
        from jsonschema import Draft202012Validator
        from jsonschema.exceptions import SchemaError
        latest = {}
        for report in inventories:
            if isinstance(report, dict) and 'path' in report:
                payload, workspace, observed = {'endpoints':[report]}, 'direct', utcnow()
            elif isinstance(report, dict):
                payload, workspace, observed = report, report.get('workspace_id','direct'), utcnow()
            else:
                payload, workspace, observed = report.metadata_json, report.metadata_json.get('workspace_id'), report.received_at
            if not isinstance(payload,dict) or not workspace: continue
            if workspace not in latest or latest[workspace][0] < observed: latest[workspace]=(observed,payload)
        endpoints=[]; invalid=False
        for _,payload in latest.values():
            entries=payload.get('endpoints')
            if not isinstance(entries,list): invalid=True;continue
            for entry in entries:
                if not isinstance(entry,dict) or not isinstance(entry.get('path'),str) or not isinstance(entry.get('method'),str): invalid=True;continue
                try:
                    for side in ('request_schema','response_schema'):
                        schema=entry.get(side)
                        if not isinstance(schema,dict): raise SchemaError('Missing schema')
                        Draft202012Validator.check_schema(schema)
                except SchemaError:
                    invalid=True;continue
                endpoints.append(entry)
        result=[]
        for c in contracts:
            matching=[x for x in endpoints if x['path']==c.endpoint and x['method'].upper()==c.method.upper()]
            if not latest: status,reason,issues='UNVERIFIED','No implementation OpenAPI inventory has been reported.',[]
            elif invalid: status,reason,issues='UNVERIFIED','An implementation inventory is invalid or incomplete.',[]
            elif not endpoints: status,reason,issues='UNVERIFIED','The reported implementation inventory is empty.',[]
            elif not matching: status,reason,issues='UNVERIFIED','The approved endpoint is absent from the reported inventory; coverage may be incomplete.',[]
            else:
                found=matching[-1];issues=[];unknown=[]
                actual_auth=found.get('authentication_required')
                if actual_auth is None: unknown.append('authentication requirement')
                elif actual_auth != c.authentication_required: issues.append('authentication requirement')
                codes=found.get('status_codes')
                if not codes: unknown.append('status codes')
                else:
                    for code in (c.error_responses or {}):
                        if str(code).isdigit() and int(code) not in codes: issues.append(f'missing status {code}')
                for side,approved in [('request_schema',c.request_schema or {}),('response_schema',c.response_schema or {})]:
                    actual=found.get(side,{})
                    properties=actual.get('properties',{}) if isinstance(actual,dict) else {}
                    if not isinstance(properties,dict): unknown.append(f'{side} properties');continue
                    required=set(actual.get('required',[])) if isinstance(actual.get('required',[]),list) else set()
                    for field in approved.get('required',[]):
                        if field not in properties: issues.append(f'{side}: missing {field}')
                        elif field not in required: issues.append(f'{side}: {field} became optional')
                    for name,schema in approved.get('properties',{}).items():
                        other=properties.get(name)
                        if isinstance(other,dict) and other.get('type') and schema.get('type') and other['type'] != schema['type']:
                            issues.append(f'{side}: type of {name}')
                if issues: status,reason='FAILED','Reported implementation differs from the approved contract.'
                elif unknown: status,reason='UNVERIFIED','Reported inventory lacks '+', '.join(unknown)+'.'
                else: status,reason='PASSED','Reported static schema matches the approved contract; runtime behavior remains untested.'
            result.append({'contract_id':c.id,'name':c.name,'endpoint':c.endpoint,'method':c.method,'version':c.version,
                           'status':status,'reason':reason,'issues':issues,'evidence_source':'agent_reported_openapi' if latest else 'none'})
        return result

    def check(self, contracts, inventories):
        result=[]
        for outcome in self.evaluate(contracts,inventories):
            if outcome['status']=='PASSED': continue
            unknown=outcome['status']=='UNVERIFIED'
            result.append(finding('API_CONTRACT_UNVERIFIED' if unknown else 'API_CONTRACT_MISMATCH',
                'INFORMATION' if unknown else 'HIGH',f'{outcome["status"]}: {outcome["method"]} {outcome["endpoint"]}',
                outcome['reason']+(' '+', '.join(outcome['issues']) if outcome['issues'] else ''),
                evidence={'contract_id':outcome['contract_id'],'verification_status':outcome['status'],'issues':outcome['issues'],
                          'evidence_source':outcome['evidence_source']},
                resolution='Provide a valid implementation OpenAPI inventory and run contract tests.' if unknown else 'Review implementation and run contract tests before publishing.',
                approval=not unknown))
        return result

class DependencyConflictDetector:
    def check(self, tasks, dependencies, manifests):
        by_id={t.id:t for t in tasks}; result=[]
        for dep in dependencies:
            task=by_id.get(dep.task_id); required=by_id.get(dep.depends_on_id)
            if task and required and task.status in {'READY','ASSIGNED','IN_PROGRESS','IN_REVIEW','COMPLETED'} and required.status!='COMPLETED':
                result.append(finding('TASK_DEPENDENCY','WARNING',f'Incomplete dependency for {task.title}',
                    f'{task.id} depends on incomplete task {required.id}.',tasks=[task.id,required.id],
                    evidence={'dependency_id':dep.id,'confidence':'database_state'},resolution='Complete the prerequisite or revise task status.'))
        versions=defaultdict(dict)
        for m in manifests:
            for name,version in m.get('dependencies',{}).items(): versions[name][m.get('branch','unknown')]=version
        for name,branches in versions.items():
            if len(set(branches.values()))>1:
                result.append(finding('DEPENDENCY_VERSION','WARNING',f'Dependency mismatch: {name}',
                    'Reported manifests require different versions.',files=[m.get('path','') for m in manifests if name in m.get('dependencies',{})],
                    evidence={'package':name,'versions':branches,'confidence':'agent_reported_manifest'},
                    resolution='Review manifest and lockfile differences; choose a compatible version.'))
        return result

class ArchitectureRuleChecker:
    def check(self, events, tasks, contexts):
        result=[]; by_id={t.id:t for t in tasks}
        for event in events:
            if event.event_type!='file.changed': continue
            task=by_id.get(event.metadata_json.get('related_task_id')); path=event.metadata_json.get('path')
            if not task or not isinstance(path,str): continue
            if any(fnmatch.fnmatchcase(path,p) for p in task.restricted_files):
                result.append(finding('RESTRICTED_TASK_FILE','HIGH',f'Restricted file changed: {path}',
                    f'Task {task.id} restricts changes to {path}.',files=[path],tasks=[task.id],members=[event.user_id],devices=[event.device_id],
                    evidence={'event_id':event.event_id,'confidence':'reported_change'},resolution='Ask the host to review task boundaries.',approval=True))
        return result

class ValidationRunner:
    """Coordinator policy: dispatch identifiers only; execution remains on registered agents."""
    ALLOWED_TYPES={'LINT','FORMAT','TYPECHECK','UNIT_TEST','INTEGRATION_TEST','API_CONTRACT','DEPENDENCY','BUILD','GIT_DIFF'}
    @staticmethod
    def validate_check(check):
        if check.check_type not in ValidationRunner.ALLOWED_TYPES or check.command_kind not in {'npm_script','git_diff'}: raise ValueError('Unsupported validation check')
        if check.command_kind=='npm_script' and (not check.script_name or not check.script_name.replace('-','').replace('_','').isalnum()): raise ValueError('Invalid script identifier')
        if not 1 <= check.timeout_seconds <= 300: raise ValueError('Invalid timeout')

class ConflictReportService:
    def sync(self, db:Session, project_id:str, findings:list[dict], reports=None, contract_outcomes=None):
        seen=set()
        for data in findings:
            fingerprint=hashlib.sha256(json.dumps([data['conflict_type'],data['affected_files'],data['affected_tasks'],data['involved_members'],data['evidence'].get('rule_id'),data['evidence'].get('dependency_id'),data['evidence'].get('contract_id')],sort_keys=True).encode()).hexdigest()
            seen.add(fingerprint)
            row=db.scalar(select(ConflictRecord).where(ConflictRecord.project_id==project_id,ConflictRecord.fingerprint==fingerprint))
            if row is None:
                row=ConflictRecord(project_id=project_id,fingerprint=fingerprint,**data);db.add(row);db.flush()
                db.add(ConflictStatusChange(conflict_id=row.id,new_status='OPEN',reason='Current evidence produced this finding.'))
            else:
                old_events=set((row.evidence or {}).get('event_ids',[]))
                new_events=set(data['evidence'].get('event_ids',[]))
                is_new_evidence=not old_events or bool(new_events-old_events)
                if row.resolution_status in {'RESOLVED','IGNORED'} and not is_new_evidence: continue
                for key,value in data.items(): setattr(row,key,value)
                if row.resolution_status in {'RESOLVED','IGNORED'}:
                    previous=row.resolution_status;row.resolution_status='OPEN';row.resolved_at=None;row.detected_at=utcnow()
                    db.add(ConflictStatusChange(conflict_id=row.id,old_status=previous,new_status='OPEN',reason='New evidence detected after prior resolution.'))
        if reports is not None:
            latest={}
            for report in reports:
                if report.device_id not in latest or (latest[report.device_id].received_at or latest[report.device_id].collected_at)<(report.received_at or report.collected_at):
                    latest[report.device_id]=report
            rows=db.scalars(select(ConflictRecord).where(ConflictRecord.project_id==project_id,ConflictRecord.conflict_type=='FILE_OVERLAP',ConflictRecord.resolution_status.in_(['OPEN','ACKNOWLEDGED','IN_PROGRESS']))).all()
            for row in rows:
                if row.fingerprint in seen: continue
                path=row.affected_files[0] if row.affected_files else None
                branches=(row.evidence or {}).get('device_branches',{})
                expected=(row.evidence or {}).get('branches',[])
                candidates=[latest.get(device) for device in row.involved_devices]
                complete=bool(path and len(candidates)>=2 and all(r and r.received_at and
                    r.received_at.replace(tzinfo=timezone.utc)>row.detected_at.replace(tzinfo=timezone.utc) and
                    utcnow()-r.received_at.replace(tzinfo=timezone.utc)<=ACTIVE_WINDOW and
                    r.branch==(branches.get(r.device_id) if branches else r.branch) and
                    (branches or r.branch in expected) for r in candidates))
                if not complete: reason='Overlap remains active: current reports from every original device and branch are incomplete or stale.'
                elif not all(r.clean and path not in (r.changed_files or []) for r in candidates):
                    reason='Overlap remains active: at least one original workspace still reports uncommitted changes.'
                else: reason='Resolved automatically: fresh clean Git reports from every original device confirm the overlap is no longer active.'
                row.evidence={**(row.evidence or {}),'lifecycle_reason':reason}
                if complete and all(r.clean and path not in (r.changed_files or []) for r in candidates):
                    previous=row.resolution_status;row.resolution_status='RESOLVED';row.resolved_at=utcnow()
                    db.add(ConflictStatusChange(conflict_id=row.id,old_status=previous,new_status='RESOLVED',reason=reason))
        if contract_outcomes is not None:
            states={o['contract_id']:o['status'] for o in contract_outcomes}
            rows=db.scalars(select(ConflictRecord).where(ConflictRecord.project_id==project_id,ConflictRecord.conflict_type.in_(['API_CONTRACT_UNVERIFIED','API_CONTRACT_MISMATCH']),ConflictRecord.resolution_status.in_(['OPEN','ACKNOWLEDGED','IN_PROGRESS']))).all()
            for row in rows:
                if row.fingerprint in seen: continue
                state=states.get((row.evidence or {}).get('contract_id'))
                if state=='PASSED' or (row.conflict_type=='API_CONTRACT_UNVERIFIED' and state=='FAILED'):
                    reason=f'Verification state changed to {state} with newer reported inventory.'
                    previous=row.resolution_status;row.resolution_status='RESOLVED';row.resolved_at=utcnow()
                    row.evidence={**(row.evidence or {}),'lifecycle_reason':reason}
                    db.add(ConflictStatusChange(conflict_id=row.id,old_status=previous,new_status='RESOLVED',reason=reason))
        db.commit()
        return len(seen)

class ConflictAnalyzer:
    def run(self,db:Session,project_id:str,default_branch:str):
        events=db.scalars(select(AgentEvent).where(AgentEvent.project_id==project_id)).all()
        reports=db.scalars(select(GitReport).where(GitReport.project_id==project_id)).all()
        rules=db.scalars(select(FileOwnershipRule).where(FileOwnershipRule.project_id==project_id)).all()
        tasks=db.scalars(select(Task).where(Task.project_id==project_id)).all()
        deps=db.scalars(select(TaskDependency).where(TaskDependency.task_id.in_([t.id for t in tasks]))).all() if tasks else []
        contexts=db.scalars(select(ProjectContext).where(ProjectContext.project_id==project_id,ProjectContext.approval_status=='PUBLISHED')).all()
        contracts=db.scalars(select(ApiContract).where(ApiContract.project_id==project_id,ApiContract.approval_status=='PUBLISHED')).all()
        recent=[e for e in events if utcnow()-e.received_at.replace(tzinfo=timezone.utc)<=ACTIVE_WINDOW]
        inventories=[e for e in recent if e.event_type=='implementation.inventory']
        manifests=[e.metadata_json for e in recent if e.event_type=='dependency.manifest']
        contract_validator=ApiContractValidator()
        contract_outcomes=contract_validator.evaluate(contracts,inventories)
        findings=(FileOverlapDetector().check(recent,reports)+OwnershipViolationDetector().check(recent,rules)+
                  GitConflictDetector().check(reports,default_branch,recent)+contract_validator.check(contracts,inventories)+
                  DependencyConflictDetector().check(tasks,deps,manifests)+ArchitectureRuleChecker().check(recent,tasks,contexts))
        return ConflictReportService().sync(db,project_id,findings,reports=reports,contract_outcomes=contract_outcomes)
