from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Role = Literal['HOST', 'DEVELOPER', 'QA']

class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

class Register(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)

class Login(BaseModel):
    email: EmailStr
    password: str

class UserOut(ORMModel):
    id: str
    email: EmailStr
    created_at: datetime

class TokenOut(BaseModel):
    access_token: str
    token_type: str = 'bearer'

class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default='', max_length=10000)
    repository_url: str = Field(max_length=500)
    default_branch: str = Field(default='main', min_length=1, max_length=120)
    technology_stack: str = Field(default='', max_length=10000)
    architecture_summary: str = Field(default='', max_length=20000)

    @field_validator('repository_url')
    @classmethod
    def valid_repo(cls, value: str) -> str:
        from urllib.parse import urlparse
        u = urlparse(value)
        if u.scheme != 'https' or not u.hostname or u.username or u.password:
            raise ValueError('Repository URL must be an HTTPS URL without credentials')
        return value

class ProjectPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=10000)
    repository_url: str | None = None
    default_branch: str | None = Field(default=None, min_length=1, max_length=120)
    technology_stack: str | None = None
    architecture_summary: str | None = None

    @field_validator('repository_url')
    @classmethod
    def valid_repo(cls, value: str | None) -> str | None:
        return ProjectIn.valid_repo(value) if value is not None else None

class ProjectOut(ORMModel):
    id: str
    name: str
    description: str
    repository_url: str
    default_branch: str
    technology_stack: str
    architecture_summary: str
    owner_id: str
    status: str
    created_at: datetime
    updated_at: datetime

class MemberIn(BaseModel):
    email: EmailStr
    role: Role = 'DEVELOPER'

class RoleIn(BaseModel):
    role: Role

class MemberOut(BaseModel):
    user_id: str
    email: EmailStr
    role: Role

class InviteIn(BaseModel):
    role: Literal['DEVELOPER', 'QA'] = 'DEVELOPER'
    expires_in_hours: int = Field(default=24, ge=1, le=168)
    usage_limit: int = Field(default=1, ge=1, le=100)

class InviteOut(BaseModel):
    id: str
    code: str
    expires_at: datetime

class InvitationOut(BaseModel):
    id: str
    project_id: str
    role: Role
    expires_at: datetime
    usage_limit: int
    uses: int
    status: Literal['ACTIVE','EXPIRED','USED','REVOKED']
    created_at: datetime

class InviteInfo(BaseModel):
    project_id: str
    project_name: str
    role: Role
    expires_at: datetime
    host_name: str
    coordinator_url: str

class JoinIn(BaseModel):
    code: str

class DeviceIn(BaseModel):
    project_id: str
    device_name: str = Field(min_length=1, max_length=120)
    operating_system: str = Field(min_length=1, max_length=80)
    agent_version: str = Field(min_length=1, max_length=80)

class DevicePatch(BaseModel):
    device_name: str | None = Field(default=None, min_length=1, max_length=120)
    agent_version: str | None = Field(default=None, min_length=1, max_length=80)

class HeartbeatIn(BaseModel):
    device_id: str

class DeviceOut(ORMModel):
    id: str
    user_id: str
    project_id: str
    device_name: str
    operating_system: str
    agent_version: str
    connection_status: str
    agent_enrollment_status: str = 'NOT_ENROLLED'
    worker_status: str = 'DISCONNECTED'
    worker_capacity: int = 0
    active_work_items: int = 0
    worker_handlers: list[str] = Field(default_factory=list)
    worker_reported_at: datetime | None = None
    active_workloads: list[str] = Field(default_factory=list)
    last_seen_at: datetime
    registered_at: datetime
