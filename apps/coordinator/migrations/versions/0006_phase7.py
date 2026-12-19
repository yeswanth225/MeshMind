"""Phase 7 conflict and validation records.

Revision ID: 0006_phase7
Revises: 0005_phase6
"""
from alembic import op
from app.models import FileOwnershipRule, ConflictRecord, ConflictStatusChange, ValidationCheck, ValidationResult

revision = '0006_phase7'
down_revision = '0005_phase6'
branch_labels = None
depends_on = None

tables = [FileOwnershipRule.__table__, ConflictRecord.__table__, ConflictStatusChange.__table__, ValidationCheck.__table__, ValidationResult.__table__]

def upgrade():
    bind = op.get_bind()
    for table in tables:
        table.create(bind, checkfirst=True)

def downgrade():
    bind = op.get_bind()
    for table in reversed(tables):
        table.drop(bind, checkfirst=True)
