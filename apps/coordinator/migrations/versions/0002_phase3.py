"""Task coordination and Git reports.

Revision ID: 0002_phase3
Revises: 0001_phase2
"""
from alembic import op
from app.models import Task, TaskDependency, TaskActivity, GitReport

revision = '0002_phase3'
down_revision = '0001_phase2'
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    for table in (Task.__table__, TaskDependency.__table__, TaskActivity.__table__, GitReport.__table__):
        table.create(bind=bind)

def downgrade():
    bind = op.get_bind()
    for table in (GitReport.__table__, TaskActivity.__table__, TaskDependency.__table__, Task.__table__):
        table.drop(bind=bind)
