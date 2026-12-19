"""Record conflict lifecycle reasons.

Revision ID: 0007_phase7_corrections
Revises: 0006_phase7
"""
from alembic import op
import sqlalchemy as sa

revision = '0007_phase7_corrections'
down_revision = '0006_phase7'
branch_labels = None
depends_on = None

def upgrade():
    if 'reason' not in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('conflict_status_changes')}:
        op.add_column('conflict_status_changes', sa.Column('reason', sa.String(length=500), nullable=True))

def downgrade():
    if 'reason' in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('conflict_status_changes')}:
        op.drop_column('conflict_status_changes', 'reason')
