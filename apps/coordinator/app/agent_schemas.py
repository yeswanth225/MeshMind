from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field, field_validator
from pydantic import model_validator
from datetime import timezone, timedelta

EventType = Literal['agent.connected','agent.disconnected','member.connected','member.disconnected','device.heartbeat','file.changed','git.branch.updated','git.commit','workspace.status','task.updated','conflict.detected']
StoredEventType = Literal['agent.connected','agent.disconnected','member.connected','member.disconnected','device.heartbeat','file.changed','git.branch.updated','git.commit','workspace.status','task.updated','conflict.detected','git.merge-check','dependency.manifest','implementation.inventory']

class EventOut(BaseModel):
    event_id: UUID
    event_type: StoredEventType
    project_id: UUID
    device_id: UUID
    user_id: UUID
    timestamp: datetime
    metadata: dict

class EventEnvelope(BaseModel):
    event_id: UUID
    event_type: EventType
    project_id: UUID
    device_id: UUID
    user_id: UUID
    timestamp: datetime
    metadata: dict = Field(default_factory=dict)

    @field_validator('metadata')
    @classmethod
    def bounded(cls, value: dict) -> dict:
        import json
        if len(json.dumps(value)) > 10000: raise ValueError('Event metadata too large')
        def sensitive(item):
            if isinstance(item,dict): return any(k.lower() in {'content','source','password','token','secret','api_key','private_key'} or sensitive(v) for k,v in item.items())
            if isinstance(item,list): return any(sensitive(v) for v in item)
            return False
        if sensitive(value):
            raise ValueError('Source content and credentials are not allowed in metadata')
        return value

    @model_validator(mode='after')
    def event_details(self):
        now=datetime.now(timezone.utc)
        if self.timestamp.tzinfo is None or abs(now-self.timestamp)>timedelta(days=7): raise ValueError('Invalid event timestamp')
        if self.event_type in {'file.changed','git.branch.updated','git.commit','workspace.status'}:
            try: UUID(str(self.metadata.get('workspace_id')))
            except ValueError as exc: raise ValueError('workspace_id is required') from exc
        if self.event_type=='file.changed':
            path=self.metadata.get('path')
            if not isinstance(path,str) or not path or len(path)>500 or path.startswith(('/','\\')) or '..' in path.replace('\\','/').split('/') or self.metadata.get('change_type') not in {'created','modified','renamed','deleted'}:
                raise ValueError('Invalid file event')
        return self

class DeviceCredential(BaseModel):
    device_id: str
    device_token: str

class AgentEnrollmentCreateOut(BaseModel):
    code: str
    expires_at: datetime

class AgentEnrollmentRedeemIn(BaseModel):
    code: str = Field(min_length=32,max_length=128,pattern=r'^[A-Za-z0-9_-]+$')
    device_name: str = Field(min_length=1,max_length=120)
    operating_system: str = Field(min_length=1,max_length=80)
    agent_version: str = Field(min_length=1,max_length=80)

class AgentEnrollmentRedeemOut(DeviceCredential):
    user_id: str

class WorkspaceOut(BaseModel):
    workspace_id: str
    device_id: str
    project_id: str
    repository_url: str
    branch: str | None
    status: str
    last_reported_at: datetime
