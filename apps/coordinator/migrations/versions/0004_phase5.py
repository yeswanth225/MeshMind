"""Prompt snapshots.

Revision ID: 0004_phase5
Revises: 0003_phase4
"""
from alembic import op
from app.models import PromptSnapshot

revision = '0004_phase5'
down_revision = '0003_phase4'
branch_labels = None
depends_on = None

def upgrade(): PromptSnapshot.__table__.create(bind=op.get_bind())
def downgrade(): PromptSnapshot.__table__.drop(bind=op.get_bind())
