from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import String, Text, DateTime as SQLDateTime, ForeignKey, Integer, UniqueConstraint, Index, JSON, LargeBinary, CheckConstraint
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base


class DateTime(TypeDecorator):
    """SQLite stores UTC without offsets; restore them before API serialization.

    The underlying SQL DATETIME type and existing schema are unchanged.
    """
    impl=SQLDateTime
    cache_ok=True

    def process_bind_param(self,value,dialect):
        if value is None:return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

    def process_result_value(self,value,dialect):
        if value is None:return None
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

def utcnow() -> datetime:
    return datetime.now(timezone.utc)

def uid() -> str:
    return str(uuid4())

class User(Base):
    __tablename__ = 'users'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class RevokedToken(Base):
    __tablename__ = 'revoked_tokens'
    jti: Mapped[str] = mapped_column(String(36), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

class Project(Base):
    __tablename__ = 'projects'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default='')
    repository_url: Mapped[str] = mapped_column(String(500))
    default_branch: Mapped[str] = mapped_column(String(120), default='main')
    technology_stack: Mapped[str] = mapped_column(Text, default='')
    architecture_summary: Mapped[str] = mapped_column(Text, default='')
    owner_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    status: Mapped[str] = mapped_column(String(20), default='ACTIVE')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

class Membership(Base):
    __tablename__ = 'memberships'
    __table_args__ = (UniqueConstraint('project_id', 'user_id'), Index('ix_memberships_user', 'user_id'))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'))
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    role: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class Invitation(Base):
    __tablename__ = 'invitations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'))
    creator_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    role: Mapped[str] = mapped_column(String(20), default='DEVELOPER')
    kind: Mapped[str] = mapped_column(String(20), default='MEMBER')
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    usage_limit: Mapped[int] = mapped_column(Integer, default=1)
    uses: Mapped[int] = mapped_column(Integer, default=0)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class AgentEnrollmentCode(Base):
    __tablename__ = 'agent_enrollment_codes'
    __table_args__ = (Index('ix_agent_enrollment_owner_expiry','project_id','user_id','expires_at'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class Device(Base):
    __tablename__ = 'devices'
    __table_args__ = (UniqueConstraint('user_id', 'project_id', 'device_name'), Index('ix_devices_project', 'project_id'))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'))
    device_name: Mapped[str] = mapped_column(String(120))
    operating_system: Mapped[str] = mapped_column(String(80))
    agent_version: Mapped[str] = mapped_column(String(80))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    credential_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    credential_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    connection_status: Mapped[str] = mapped_column(String(20), default='OFFLINE')

class Task(Base):
    __tablename__ = 'tasks'
    __table_args__ = (Index('ix_tasks_project_status', 'project_id', 'status'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default='')
    assigned_user_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    assigned_device_id: Mapped[str | None] = mapped_column(ForeignKey('devices.id'), nullable=True)
    target_module: Mapped[str] = mapped_column(String(200), default='')
    priority: Mapped[int] = mapped_column(Integer, default=3)
    status: Mapped[str] = mapped_column(String(24), default='BACKLOG')
    progress: Mapped[int | None] = mapped_column(Integer, nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    branch_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    allowed_files: Mapped[list] = mapped_column(JSON, default=list)
    restricted_files: Mapped[list] = mapped_column(JSON, default=list)
    technologies: Mapped[list] = mapped_column(JSON, default=list)
    acceptance_criteria: Mapped[list] = mapped_column(JSON, default=list)
    expected_output: Mapped[str] = mapped_column(Text, default='')
    testing_requirements: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

class TaskDependency(Base):
    __tablename__ = 'task_dependencies'
    __table_args__ = (UniqueConstraint('task_id', 'depends_on_id'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    task_id: Mapped[str] = mapped_column(ForeignKey('tasks.id'), index=True)
    depends_on_id: Mapped[str] = mapped_column(ForeignKey('tasks.id'), index=True)
    dependency_type: Mapped[str] = mapped_column(String(20), default='REQUIRED')

class TaskActivity(Base):
    __tablename__ = 'task_activity'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    task_id: Mapped[str] = mapped_column(ForeignKey('tasks.id'), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    action: Mapped[str] = mapped_column(String(40))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class TaskArtifact(Base):
    __tablename__='task_artifacts'
    __table_args__=(UniqueConstraint('task_id','sha256','direction',name='uq_task_artifact_digest_direction'),CheckConstraint("direction IN ('INPUT','OUTPUT')",name='ck_task_artifact_direction'),CheckConstraint('size_bytes > 0 AND size_bytes <= 5242880',name='ck_task_artifact_size'))
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    task_id: Mapped[str]=mapped_column(ForeignKey('tasks.id'),index=True)
    project_id: Mapped[str]=mapped_column(ForeignKey('projects.id'),index=True)
    device_id: Mapped[str|None]=mapped_column(ForeignKey('devices.id'),nullable=True)
    uploaded_by: Mapped[str]=mapped_column(ForeignKey('users.id'))
    direction: Mapped[str]=mapped_column(String(10))
    file_name: Mapped[str]=mapped_column(String(200))
    sha256: Mapped[str]=mapped_column(String(64))
    size_bytes: Mapped[int]=mapped_column(Integer)
    content: Mapped[bytes]=mapped_column(LargeBinary)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)

class GitReport(Base):
    __tablename__ = 'git_reports'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    device_id: Mapped[str] = mapped_column(ForeignKey('devices.id'))
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    branch: Mapped[str] = mapped_column(String(200))
    remote: Mapped[str | None] = mapped_column(String(200), nullable=True)
    upstream: Mapped[str | None] = mapped_column(String(200), nullable=True)
    ahead: Mapped[int] = mapped_column(Integer, default=0)
    behind: Mapped[int] = mapped_column(Integer, default=0)
    changed_files: Mapped[list] = mapped_column(JSON, default=list)
    commits: Mapped[list] = mapped_column(JSON, default=list)
    clean: Mapped[bool] = mapped_column(default=True)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class ProjectContext(Base):
    __tablename__ = 'project_contexts'
    __table_args__ = (UniqueConstraint('document_id', 'version'), Index('ix_context_project_type', 'project_id', 'context_type'))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    document_id: Mapped[str] = mapped_column(String(36), index=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    context_type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer)
    approval_status: Mapped[str] = mapped_column(String(20), default='DRAFT')
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    approved_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    affected_modules: Mapped[list] = mapped_column(JSON, default=list)
    affected_task_ids: Mapped[list] = mapped_column(JSON, default=list)

class ApiContract(Base):
    __tablename__ = 'api_contracts'
    __table_args__ = (UniqueConstraint('document_id', 'version'), Index('ix_contract_project_name', 'project_id', 'name'))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    document_id: Mapped[str] = mapped_column(String(36), index=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    name: Mapped[str] = mapped_column(String(200))
    endpoint: Mapped[str] = mapped_column(String(500))
    method: Mapped[str] = mapped_column(String(10))
    request_schema: Mapped[dict] = mapped_column(JSON, default=dict)
    response_schema: Mapped[dict] = mapped_column(JSON)
    error_responses: Mapped[dict] = mapped_column(JSON, default=dict)
    authentication_required: Mapped[bool] = mapped_column(default=True)
    version: Mapped[int] = mapped_column(Integer)
    approval_status: Mapped[str] = mapped_column(String(20), default='DRAFT')
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    approved_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    affected_modules: Mapped[list] = mapped_column(JSON, default=list)
    affected_task_ids: Mapped[list] = mapped_column(JSON, default=list)

class MockApiConfig(Base):
    __tablename__ = 'mock_api_configs'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    contract_id: Mapped[str] = mapped_column(ForeignKey('api_contracts.id'), unique=True)
    response_body: Mapped[dict] = mapped_column(JSON)
    enabled: Mapped[bool] = mapped_column(default=False)
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class PromptSnapshot(Base):
    __tablename__ = 'prompt_snapshots'
    __table_args__ = (UniqueConstraint('task_id','version'), Index('ix_prompt_task_created', 'task_id','created_at'))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    task_id: Mapped[str] = mapped_column(ForeignKey('tasks.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    input_hash: Mapped[str] = mapped_column(String(64), index=True)
    context_versions: Mapped[list] = mapped_column(JSON, default=list)
    contract_versions: Mapped[list] = mapped_column(JSON, default=list)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    edited: Mapped[bool] = mapped_column(default=False)

class AgentWorkspace(Base):
    __tablename__ = 'agent_workspaces'
    __table_args__ = (UniqueConstraint('device_id','workspace_id'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    workspace_id: Mapped[str] = mapped_column(String(36))
    device_id: Mapped[str] = mapped_column(ForeignKey('devices.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    repository_url: Mapped[str] = mapped_column(String(500))
    branch: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default='UNKNOWN')
    last_reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class AgentEvent(Base):
    __tablename__ = 'agent_events'
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(40), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    device_id: Mapped[str] = mapped_column(ForeignKey('devices.id'), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    metadata_json: Mapped[dict] = mapped_column('metadata', JSON)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class FileOwnershipRule(Base):
    __tablename__ = 'file_ownership_rules'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    pattern: Mapped[str] = mapped_column(String(300))
    ownership_type: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class ConflictRecord(Base):
    __tablename__ = 'conflict_records'
    __table_args__ = (UniqueConstraint('project_id', 'fingerprint'), Index('ix_conflicts_project_status', 'project_id', 'resolution_status'))
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'))
    fingerprint: Mapped[str] = mapped_column(String(64))
    conflict_type: Mapped[str] = mapped_column(String(50))
    severity: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    affected_files: Mapped[list] = mapped_column(JSON, default=list)
    affected_tasks: Mapped[list] = mapped_column(JSON, default=list)
    involved_members: Mapped[list] = mapped_column(JSON, default=list)
    involved_devices: Mapped[list] = mapped_column(JSON, default=list)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    suggested_resolution: Mapped[str] = mapped_column(Text)
    resolution_status: Mapped[str] = mapped_column(String(20), default='OPEN')
    requires_human_approval: Mapped[bool] = mapped_column(default=False)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class ConflictStatusChange(Base):
    __tablename__ = 'conflict_status_changes'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    conflict_id: Mapped[str] = mapped_column(ForeignKey('conflict_records.id'), index=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    old_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    new_status: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class ValidationCheck(Base):
    __tablename__ = 'validation_checks'
    __table_args__ = (UniqueConstraint('project_id', 'identifier'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    identifier: Mapped[str] = mapped_column(String(100))
    check_type: Mapped[str] = mapped_column(String(30))
    command_kind: Mapped[str] = mapped_column(String(20))
    script_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    workspace_id: Mapped[str] = mapped_column(String(36))
    device_id: Mapped[str] = mapped_column(ForeignKey('devices.id'))
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=60)
    requires_approval: Mapped[bool] = mapped_column(default=False)
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))

class ValidationResult(Base):
    __tablename__ = 'validation_results'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    task_id: Mapped[str | None] = mapped_column(ForeignKey('tasks.id'), nullable=True)
    device_id: Mapped[str] = mapped_column(ForeignKey('devices.id'))
    check_type: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20))
    command_identifier: Mapped[str] = mapped_column(String(100))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    output_summary: Mapped[str] = mapped_column(Text, default='')
    failure_summary: Mapped[str] = mapped_column(Text, default='')
    execution_metadata: Mapped[dict] = mapped_column(JSON, default=dict)

class CodeReview(Base):
    __tablename__ = 'code_reviews'
    __table_args__ = (Index('ix_reviews_project_status','project_id','status'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    task_id: Mapped[str] = mapped_column(ForeignKey('tasks.id'), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    reviewer_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), nullable=True)
    device_id: Mapped[str] = mapped_column(ForeignKey('devices.id'))
    branch: Mapped[str] = mapped_column(String(200))
    target_branch: Mapped[str] = mapped_column(String(200))
    head_sha: Mapped[str] = mapped_column(String(40))
    changed_files: Mapped[list] = mapped_column(JSON, default=list)
    commits: Mapped[list] = mapped_column(JSON, default=list)
    git_report_id: Mapped[str] = mapped_column(ForeignKey('git_reports.id'))
    status: Mapped[str] = mapped_column(String(24), default='IN_REVIEW')
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class ReviewComment(Base):
    __tablename__ = 'review_comments'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    review_id: Mapped[str] = mapped_column(ForeignKey('code_reviews.id'), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    body: Mapped[str] = mapped_column(Text)
    file_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class IntegrationAuthorization(Base):
    __tablename__ = 'integration_authorizations'
    __table_args__ = (UniqueConstraint('review_id','head_sha'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    review_id: Mapped[str] = mapped_column(ForeignKey('code_reviews.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    host_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    device_id: Mapped[str] = mapped_column(ForeignKey('devices.id'))
    head_sha: Mapped[str] = mapped_column(String(40))
    target_branch: Mapped[str] = mapped_column(String(200))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class IntegrationRecord(Base):
    __tablename__ = 'integration_records'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    authorization_id: Mapped[str] = mapped_column(ForeignKey('integration_authorizations.id'), unique=True)
    review_id: Mapped[str] = mapped_column(ForeignKey('code_reviews.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    device_id: Mapped[str] = mapped_column(ForeignKey('devices.id'))
    source_sha: Mapped[str] = mapped_column(String(40))
    target_before_sha: Mapped[str] = mapped_column(String(40))
    target_after_sha: Mapped[str] = mapped_column(String(40))
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class DemoMessage(Base):
    __tablename__ = 'demo_messages'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    device_id: Mapped[str] = mapped_column(ForeignKey('devices.id'), index=True)
    sender_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    content: Mapped[str] = mapped_column(String(300))
    response: Mapped[str | None] = mapped_column(String(300), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default='SENT')
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

class DemoJob(Base):
    __tablename__ = 'demo_jobs'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    status: Mapped[str] = mapped_column(String(20), default='RUNNING')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class DemoBatch(Base):
    __tablename__ = 'demo_batches'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    job_id: Mapped[str] = mapped_column(ForeignKey('demo_jobs.id'), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    device_id: Mapped[str] = mapped_column(ForeignKey('devices.id'), index=True)
    workspace_id: Mapped[str] = mapped_column(String(36))
    image_names: Mapped[list] = mapped_column(JSON)
    results: Mapped[list] = mapped_column(JSON, default=list)
    processed_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default='ASSIGNED')
    error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class BrowserTask(Base):
    __tablename__ = 'browser_tasks'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    project_id: Mapped[str] = mapped_column(ForeignKey('projects.id'), index=True)
    device_id: Mapped[str] = mapped_column(ForeignKey('devices.id'), index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    status: Mapped[str] = mapped_column(String(20), default='ASSIGNED')
    processed_count: Mapped[int] = mapped_column(Integer, default=0)
    result_checksum: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class DistributedWorkload(Base):
    __tablename__='distributed_workloads'
    __table_args__=(Index('ix_workloads_project_status','project_id','status'),CheckConstraint('priority >= 1 AND priority <= 5',name='ck_workload_priority'),CheckConstraint('batch_size >= 1 AND batch_size <= 25',name='ck_workload_batch_size'),CheckConstraint('max_concurrency >= 1 AND max_concurrency <= 64',name='ck_workload_max_concurrency'))
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    project_id: Mapped[str]=mapped_column(ForeignKey('projects.id'),index=True)
    created_by: Mapped[str]=mapped_column(ForeignKey('users.id'))
    title: Mapped[str]=mapped_column(String(200))
    handler_id: Mapped[str]=mapped_column(String(80),default='image.resize.v1')
    status: Mapped[str]=mapped_column(String(20),default='UPLOADING')
    priority: Mapped[int]=mapped_column(Integer,default=3)
    batch_size: Mapped[int]=mapped_column(Integer,default=10)
    max_concurrency: Mapped[int]=mapped_column(Integer,default=16)
    options: Mapped[dict]=mapped_column(JSON,default=dict)
    input_count: Mapped[int]=mapped_column(Integer,default=0)
    total_input_bytes: Mapped[int]=mapped_column(Integer,default=0)
    retry_count: Mapped[int]=mapped_column(Integer,default=0)
    result_manifest: Mapped[list]=mapped_column(JSON,default=list)
    error_summary: Mapped[str|None]=mapped_column(Text,nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
    started_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow,onupdate=utcnow)
    completed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)

class DistributedWorkItem(Base):
    __tablename__='distributed_work_items'
    __table_args__=(UniqueConstraint('workload_id','sequence',name='uq_work_item_workload_sequence'),Index('ix_work_items_queue','status','created_at'),Index('ix_work_items_worker_status','assigned_device_id','status'),CheckConstraint('attempt_count >= 0 AND attempt_count <= 3',name='ck_work_item_attempt_count'))
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workload_id: Mapped[str]=mapped_column(ForeignKey('distributed_workloads.id'),index=True)
    sequence: Mapped[int]=mapped_column(Integer)
    input_artifact_ids: Mapped[list]=mapped_column(JSON,default=list)
    status: Mapped[str]=mapped_column(String(32),default='QUEUED')
    assigned_device_id: Mapped[str|None]=mapped_column(ForeignKey('devices.id'),nullable=True,index=True)
    assigned_user_id: Mapped[str|None]=mapped_column(ForeignKey('users.id'),nullable=True)
    lease_id: Mapped[str|None]=mapped_column(String(64),nullable=True)
    lease_expires_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    attempt_count: Mapped[int]=mapped_column(Integer,default=0)
    completed_units: Mapped[int]=mapped_column(Integer,default=0)
    total_units: Mapped[int]=mapped_column(Integer,default=0)
    output_manifest: Mapped[list]=mapped_column(JSON,default=list)
    failure_reason: Mapped[str|None]=mapped_column(Text,nullable=True)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
    assigned_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    started_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    completed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow,onupdate=utcnow)

class WorkloadArtifact(Base):
    __tablename__='workload_artifacts'
    __table_args__=(UniqueConstraint('workload_id','direction','file_name',name='uq_workload_artifact_name'),CheckConstraint("direction IN ('INPUT','OUTPUT')",name='ck_workload_artifact_direction'),CheckConstraint('size_bytes > 0 AND size_bytes <= 5242880',name='ck_workload_artifact_size'))
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workload_id: Mapped[str]=mapped_column(ForeignKey('distributed_workloads.id'),index=True)
    work_item_id: Mapped[str|None]=mapped_column(ForeignKey('distributed_work_items.id'),nullable=True,index=True)
    source_artifact_id: Mapped[str|None]=mapped_column(ForeignKey('workload_artifacts.id'),nullable=True)
    device_id: Mapped[str|None]=mapped_column(ForeignKey('devices.id'),nullable=True)
    uploaded_by: Mapped[str]=mapped_column(ForeignKey('users.id'))
    direction: Mapped[str]=mapped_column(String(10))
    file_name: Mapped[str]=mapped_column(String(200))
    sha256: Mapped[str]=mapped_column(String(64))
    size_bytes: Mapped[int]=mapped_column(Integer)
    content: Mapped[bytes]=mapped_column(LargeBinary)
    metadata_json: Mapped[dict]=mapped_column('metadata',JSON,default=dict)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)

class WorkerProfile(Base):
    __tablename__='worker_profiles'
    __table_args__=(CheckConstraint('max_concurrency >= 0 AND max_concurrency <= 4',name='ck_worker_profile_concurrency'),)
    device_id: Mapped[str]=mapped_column(ForeignKey('devices.id'),primary_key=True)
    max_concurrency: Mapped[int]=mapped_column(Integer,default=1)
    handler_ids: Mapped[list]=mapped_column(JSON,default=list)
    cpu_cores: Mapped[int|None]=mapped_column(Integer,nullable=True)
    total_memory_bytes: Mapped[int|None]=mapped_column(Integer,nullable=True)
    available_memory_bytes: Mapped[int|None]=mapped_column(Integer,nullable=True)
    reported_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)

class WorkloadEvent(Base):
    __tablename__='workload_events'
    __table_args__=(Index('ix_workload_events_workload_created','workload_id','created_at'),)
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    workload_id: Mapped[str]=mapped_column(ForeignKey('distributed_workloads.id'),index=True)
    work_item_id: Mapped[str|None]=mapped_column(ForeignKey('distributed_work_items.id'),nullable=True)
    device_id: Mapped[str|None]=mapped_column(ForeignKey('devices.id'),nullable=True)
    actor_id: Mapped[str|None]=mapped_column(ForeignKey('users.id'),nullable=True)
    event_type: Mapped[str]=mapped_column(String(40))
    details: Mapped[dict]=mapped_column(JSON,default=dict)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
