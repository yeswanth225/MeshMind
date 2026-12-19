"""Persist distributed workloads, work items, artifacts, and worker capacity."""
from alembic import op
import sqlalchemy as sa

revision='0014_distributed_workloads'
down_revision='0013_task_execution_lifecycle'
branch_labels=None
depends_on=None

def upgrade():
    tables=set(sa.inspect(op.get_bind()).get_table_names())
    if 'distributed_workloads' not in tables:
        op.create_table('distributed_workloads',
            sa.Column('id',sa.String(36),primary_key=True),
            sa.Column('project_id',sa.String(36),sa.ForeignKey('projects.id'),nullable=False),
            sa.Column('created_by',sa.String(36),sa.ForeignKey('users.id'),nullable=False),
            sa.Column('title',sa.String(200),nullable=False),
            sa.Column('handler_id',sa.String(80),nullable=False),
            sa.Column('status',sa.String(20),nullable=False),
            sa.Column('priority',sa.Integer(),nullable=False),
            sa.Column('batch_size',sa.Integer(),nullable=False),
            sa.Column('max_concurrency',sa.Integer(),nullable=False),
            sa.Column('options',sa.JSON(),nullable=False),
            sa.Column('input_count',sa.Integer(),nullable=False),
            sa.Column('total_input_bytes',sa.Integer(),nullable=False),
            sa.Column('retry_count',sa.Integer(),nullable=False),
            sa.Column('result_manifest',sa.JSON(),nullable=False),
            sa.Column('error_summary',sa.Text(),nullable=True),
            sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
            sa.Column('started_at',sa.DateTime(timezone=True),nullable=True),
            sa.Column('updated_at',sa.DateTime(timezone=True),nullable=False),
            sa.Column('completed_at',sa.DateTime(timezone=True),nullable=True),
            sa.CheckConstraint('priority >= 1 AND priority <= 5',name='ck_workload_priority'),
            sa.CheckConstraint('batch_size >= 1 AND batch_size <= 25',name='ck_workload_batch_size'),
            sa.CheckConstraint('max_concurrency >= 1 AND max_concurrency <= 64',name='ck_workload_max_concurrency'))
        op.create_index('ix_distributed_workloads_project_id','distributed_workloads',['project_id'])
        op.create_index('ix_workloads_project_status','distributed_workloads',['project_id','status'])
    tables=set(sa.inspect(op.get_bind()).get_table_names())
    if 'distributed_work_items' not in tables:
        op.create_table('distributed_work_items',
            sa.Column('id',sa.String(36),primary_key=True),
            sa.Column('workload_id',sa.String(36),sa.ForeignKey('distributed_workloads.id'),nullable=False),
            sa.Column('sequence',sa.Integer(),nullable=False),
            sa.Column('input_artifact_ids',sa.JSON(),nullable=False),
            sa.Column('status',sa.String(32),nullable=False),
            sa.Column('assigned_device_id',sa.String(36),sa.ForeignKey('devices.id'),nullable=True),
            sa.Column('assigned_user_id',sa.String(36),sa.ForeignKey('users.id'),nullable=True),
            sa.Column('lease_id',sa.String(64),nullable=True),
            sa.Column('lease_expires_at',sa.DateTime(timezone=True),nullable=True),
            sa.Column('attempt_count',sa.Integer(),nullable=False),
            sa.Column('completed_units',sa.Integer(),nullable=False),
            sa.Column('total_units',sa.Integer(),nullable=False),
            sa.Column('output_manifest',sa.JSON(),nullable=False),
            sa.Column('failure_reason',sa.Text(),nullable=True),
            sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
            sa.Column('assigned_at',sa.DateTime(timezone=True),nullable=True),
            sa.Column('started_at',sa.DateTime(timezone=True),nullable=True),
            sa.Column('completed_at',sa.DateTime(timezone=True),nullable=True),
            sa.Column('updated_at',sa.DateTime(timezone=True),nullable=False),
            sa.UniqueConstraint('workload_id','sequence',name='uq_work_item_workload_sequence'),
            sa.CheckConstraint('attempt_count >= 0 AND attempt_count <= 3',name='ck_work_item_attempt_count'))
        op.create_index('ix_distributed_work_items_workload_id','distributed_work_items',['workload_id'])
        op.create_index('ix_distributed_work_items_assigned_device_id','distributed_work_items',['assigned_device_id'])
        op.create_index('ix_work_items_queue','distributed_work_items',['status','created_at'])
        op.create_index('ix_work_items_worker_status','distributed_work_items',['assigned_device_id','status'])
    tables=set(sa.inspect(op.get_bind()).get_table_names())
    if 'workload_artifacts' not in tables:
        op.create_table('workload_artifacts',
            sa.Column('id',sa.String(36),primary_key=True),
            sa.Column('workload_id',sa.String(36),sa.ForeignKey('distributed_workloads.id'),nullable=False),
            sa.Column('work_item_id',sa.String(36),sa.ForeignKey('distributed_work_items.id'),nullable=True),
            sa.Column('source_artifact_id',sa.String(36),sa.ForeignKey('workload_artifacts.id'),nullable=True),
            sa.Column('device_id',sa.String(36),sa.ForeignKey('devices.id'),nullable=True),
            sa.Column('uploaded_by',sa.String(36),sa.ForeignKey('users.id'),nullable=False),
            sa.Column('direction',sa.String(10),nullable=False),
            sa.Column('file_name',sa.String(200),nullable=False),
            sa.Column('sha256',sa.String(64),nullable=False),
            sa.Column('size_bytes',sa.Integer(),nullable=False),
            sa.Column('content',sa.LargeBinary(),nullable=False),
            sa.Column('metadata',sa.JSON(),nullable=False),
            sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
            sa.UniqueConstraint('workload_id','direction','file_name',name='uq_workload_artifact_name'),
            sa.CheckConstraint("direction IN ('INPUT','OUTPUT')",name='ck_workload_artifact_direction'),
            sa.CheckConstraint('size_bytes > 0 AND size_bytes <= 5242880',name='ck_workload_artifact_size'))
        op.create_index('ix_workload_artifacts_workload_id','workload_artifacts',['workload_id'])
        op.create_index('ix_workload_artifacts_work_item_id','workload_artifacts',['work_item_id'])
    tables=set(sa.inspect(op.get_bind()).get_table_names())
    if 'worker_profiles' not in tables:
        op.create_table('worker_profiles',
            sa.Column('device_id',sa.String(36),sa.ForeignKey('devices.id'),primary_key=True),
            sa.Column('max_concurrency',sa.Integer(),nullable=False),
            sa.Column('handler_ids',sa.JSON(),nullable=False),
            sa.Column('cpu_cores',sa.Integer(),nullable=True),
            sa.Column('total_memory_bytes',sa.Integer(),nullable=True),
            sa.Column('available_memory_bytes',sa.Integer(),nullable=True),
            sa.Column('reported_at',sa.DateTime(timezone=True),nullable=False),
            sa.CheckConstraint('max_concurrency >= 0 AND max_concurrency <= 4',name='ck_worker_profile_concurrency'))
    tables=set(sa.inspect(op.get_bind()).get_table_names())
    if 'workload_events' not in tables:
        op.create_table('workload_events',
            sa.Column('id',sa.String(36),primary_key=True),
            sa.Column('workload_id',sa.String(36),sa.ForeignKey('distributed_workloads.id'),nullable=False),
            sa.Column('work_item_id',sa.String(36),sa.ForeignKey('distributed_work_items.id'),nullable=True),
            sa.Column('device_id',sa.String(36),sa.ForeignKey('devices.id'),nullable=True),
            sa.Column('actor_id',sa.String(36),sa.ForeignKey('users.id'),nullable=True),
            sa.Column('event_type',sa.String(40),nullable=False),
            sa.Column('details',sa.JSON(),nullable=False),
            sa.Column('created_at',sa.DateTime(timezone=True),nullable=False))
        op.create_index('ix_workload_events_workload_id','workload_events',['workload_id'])
        op.create_index('ix_workload_events_workload_created','workload_events',['workload_id','created_at'])

def downgrade():
    op.drop_table('workload_events')
    op.drop_table('worker_profiles')
    op.drop_table('workload_artifacts')
    op.drop_table('distributed_work_items')
    op.drop_table('distributed_workloads')
