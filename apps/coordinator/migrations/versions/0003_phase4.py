"""Versioned context and API contracts.

Revision ID: 0003_phase4
Revises: 0002_phase3
"""
from alembic import op
from app.models import ProjectContext, ApiContract, MockApiConfig

revision = '0003_phase4'
down_revision = '0002_phase3'
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    ProjectContext.__table__.create(bind=bind)
    ApiContract.__table__.create(bind=bind)
    MockApiConfig.__table__.create(bind=bind)

def downgrade():
    bind = op.get_bind()
    MockApiConfig.__table__.drop(bind=bind)
    ApiContract.__table__.drop(bind=bind)
    ProjectContext.__table__.drop(bind=bind)
