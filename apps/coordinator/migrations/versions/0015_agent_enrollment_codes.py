"""Add short-lived, one-time agent enrollment codes."""
from alembic import op
import sqlalchemy as sa

revision='0015_agent_enrollment_codes'
down_revision='0014_distributed_workloads'
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('agent_enrollment_codes',
        sa.Column('id',sa.String(36),primary_key=True),
        sa.Column('code_hash',sa.String(64),nullable=False,unique=True),
        sa.Column('project_id',sa.String(36),sa.ForeignKey('projects.id'),nullable=False),
        sa.Column('user_id',sa.String(36),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('expires_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('consumed_at',sa.DateTime(timezone=True),nullable=True),
        sa.Column('revoked_at',sa.DateTime(timezone=True),nullable=True),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False))
    op.create_index('ix_agent_enrollment_codes_code_hash','agent_enrollment_codes',['code_hash'],unique=True)
    op.create_index('ix_agent_enrollment_owner_expiry','agent_enrollment_codes',['project_id','user_id','expires_at'])

def downgrade():
    op.drop_index('ix_agent_enrollment_owner_expiry',table_name='agent_enrollment_codes')
    op.drop_index('ix_agent_enrollment_codes_code_hash',table_name='agent_enrollment_codes')
    op.drop_table('agent_enrollment_codes')
