from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

Status = Literal['BACKLOG','READY','ASSIGNED','PENDING_ACCEPTANCE','ACCEPTED','IN_PROGRESS','BLOCKED','SUBMITTED_FOR_REVIEW','APPROVED','IN_REVIEW','VALIDATION_FAILED','FAILED','REJECTED','CANCELLED','COMPLETED']
DependencyType = Literal['REQUIRED','RELATED']

class TaskFields(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default='', max_length=20000)
    target_module: str = Field(default='', max_length=200)
    priority: int = Field(default=3, ge=1, le=5)
    allowed_files: list[str] = Field(default_factory=list, max_length=100)
    restricted_files: list[str] = Field(default_factory=list, max_length=100)
    technologies: list[str] = Field(default_factory=list, max_length=50)
    acceptance_criteria: list[str] = Field(default_factory=list, max_length=100)
    expected_output: str = Field(default='', max_length=20000)
    testing_requirements: list[str] = Field(default_factory=list, max_length=100)
    branch_name: str | None = Field(default=None, max_length=200, pattern=r'^[A-Za-z0-9][A-Za-z0-9._/-]*$')

    @field_validator('allowed_files','restricted_files')
    @classmethod
    def paths(cls, value: list[str]) -> list[str]:
        if any(not p or len(p) > 300 or p.startswith(('/', '\\')) or '..' in p.split('/') for p in value):
            raise ValueError('Files must be relative repository paths')
        return value

class TaskCreate(TaskFields): pass

class TaskPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=20000)
    target_module: str | None = Field(default=None, max_length=200)
    priority: int | None = Field(default=None, ge=1, le=5)
    allowed_files: list[str] | None = None
    restricted_files: list[str] | None = None
    technologies: list[str] | None = None
    acceptance_criteria: list[str] | None = None
    expected_output: str | None = None
    testing_requirements: list[str] | None = None
    branch_name: str | None = Field(default=None, max_length=200, pattern=r'^[A-Za-z0-9][A-Za-z0-9._/-]*$')
    status: Status | None = None

class TaskOut(TaskFields):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str
    assigned_user_id: str | None
    assigned_device_id: str | None
    status: Status
    progress: int | None = None
    accepted_at: datetime | None = None
    lease_expires_at: datetime | None = None
    failure_reason: str | None = None
    blocked_by: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

class AssignIn(BaseModel):
    user_id: str
    device_id: str | None = None

class TransitionIn(BaseModel):
    status: Status

class DependencyIn(BaseModel):
    depends_on_id: str
    dependency_type: DependencyType = 'REQUIRED'

class DependencyOut(BaseModel):
    task_id: str
    depends_on_id: str
    dependency_type: DependencyType

class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    actor_id: str
    action: str
    details: dict
    created_at: datetime

class CommitInfo(BaseModel):
    sha: str = Field(pattern=r'^[0-9a-f]{7,40}$')
    subject: str = Field(max_length=300)
    author: str = Field(max_length=200)
    committed_at: datetime

class GitReportIn(BaseModel):
    device_id: str
    branch: str = Field(max_length=200)
    remote: str | None = Field(default=None, max_length=200)
    upstream: str | None = Field(default=None, max_length=200)
    ahead: int = Field(default=0, ge=0)
    behind: int = Field(default=0, ge=0)
    changed_files: list[str] = Field(default_factory=list, max_length=500)
    commits: list[CommitInfo] = Field(default_factory=list, max_length=30)
    clean: bool
    collected_at: datetime

class GitReportOut(GitReportIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str
    user_id: str
    received_at: datetime
