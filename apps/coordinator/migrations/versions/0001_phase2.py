"""Initial Phase 2 entities.

Revision ID: 0001_phase2
Revises:
"""
from alembic import op
import sqlalchemy as sa
from app.models import User, Project, Membership, Invitation, RevokedToken

revision = '0001_phase2'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    for table in (User.__table__, RevokedToken.__table__, Project.__table__, Membership.__table__, Invitation.__table__):
        table.create(bind=bind)
    op.create_table('devices',
        sa.Column('id',sa.String(36),primary_key=True),
        sa.Column('user_id',sa.String(36),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('project_id',sa.String(36),sa.ForeignKey('projects.id'),nullable=False),
        sa.Column('device_name',sa.String(120),nullable=False),
        sa.Column('operating_system',sa.String(80),nullable=False),
        sa.Column('agent_version',sa.String(80),nullable=False),
        sa.Column('last_seen_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('registered_at',sa.DateTime(timezone=True),nullable=False),
        sa.UniqueConstraint('user_id','project_id','device_name'))
    op.create_index('ix_devices_project','devices',['project_id'])

def downgrade():
    bind = op.get_bind()
    op.drop_index('ix_devices_project',table_name='devices')
    op.drop_table('devices')
    for table in (Invitation.__table__, Membership.__table__, Project.__table__, RevokedToken.__table__, User.__table__):
        table.drop(bind=bind)
