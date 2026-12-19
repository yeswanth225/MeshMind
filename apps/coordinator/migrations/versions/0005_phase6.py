"""Agent credentials, workspaces and events.

Revision ID: 0005_phase6
Revises: 0004_phase5
"""
from alembic import op
import sqlalchemy as sa
from app.models import AgentWorkspace, AgentEvent

revision = '0005_phase6'
down_revision = '0004_phase5'
branch_labels = None
depends_on = None

def upgrade():
    with op.batch_alter_table('devices') as batch:
        batch.add_column(sa.Column('credential_hash',sa.String(64),nullable=True))
        batch.add_column(sa.Column('deactivated_at',sa.DateTime(timezone=True),nullable=True))
        batch.add_column(sa.Column('connection_status',sa.String(20),nullable=False,server_default='OFFLINE'))
    AgentWorkspace.__table__.create(bind=op.get_bind())
    AgentEvent.__table__.create(bind=op.get_bind())

def downgrade():
    AgentEvent.__table__.drop(bind=op.get_bind())
    AgentWorkspace.__table__.drop(bind=op.get_bind())
    with op.batch_alter_table('devices') as batch:
        batch.drop_column('connection_status')
        batch.drop_column('deactivated_at')
        batch.drop_column('credential_hash')
