"""Persist task execution lifecycle and lease fields."""
from alembic import op
import sqlalchemy as sa

revision='0013_task_execution_lifecycle'
down_revision='0012_invitation_revocation'
branch_labels=None
depends_on=None

def upgrade():
    existing={c['name'] for c in sa.inspect(op.get_bind()).get_columns('tasks')}
    fields=[('progress',sa.Integer(),True),('accepted_at',sa.DateTime(timezone=True),True),('lease_expires_at',sa.DateTime(timezone=True),True),('failure_reason',sa.Text(),True)]
    for name,kind,nullable in fields:
        if name not in existing:op.add_column('tasks',sa.Column(name,kind,nullable=nullable))
    if 'task_artifacts' not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table('task_artifacts',
            sa.Column('id',sa.String(length=36),primary_key=True,nullable=False),
            sa.Column('task_id',sa.String(length=36),sa.ForeignKey('tasks.id'),nullable=False),
            sa.Column('project_id',sa.String(length=36),sa.ForeignKey('projects.id'),nullable=False),
            sa.Column('device_id',sa.String(length=36),sa.ForeignKey('devices.id'),nullable=True),
            sa.Column('uploaded_by',sa.String(length=36),sa.ForeignKey('users.id'),nullable=False),
            sa.Column('direction',sa.String(length=10),nullable=False),
            sa.Column('file_name',sa.String(length=200),nullable=False),
            sa.Column('sha256',sa.String(length=64),nullable=False),
            sa.Column('size_bytes',sa.Integer(),nullable=False),
            sa.Column('content',sa.LargeBinary(),nullable=False),
            sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
            sa.UniqueConstraint('task_id','sha256','direction',name='uq_task_artifact_digest_direction'),
            sa.CheckConstraint("direction IN ('INPUT','OUTPUT')",name='ck_task_artifact_direction'),
            sa.CheckConstraint('size_bytes > 0 AND size_bytes <= 5242880',name='ck_task_artifact_size'))
        op.create_index('ix_task_artifacts_task_id','task_artifacts',['task_id'])
        op.create_index('ix_task_artifacts_project_id','task_artifacts',['project_id'])

def downgrade():
    if 'task_artifacts' in sa.inspect(op.get_bind()).get_table_names():
        op.drop_index('ix_task_artifacts_project_id',table_name='task_artifacts')
        op.drop_index('ix_task_artifacts_task_id',table_name='task_artifacts')
        op.drop_table('task_artifacts')
    for name in ('failure_reason','lease_expires_at','accepted_at','progress'):
        op.drop_column('tasks',name)
