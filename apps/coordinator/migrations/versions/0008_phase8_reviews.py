"""Phase 8 review and integration records.

Revision ID: 0008_phase8_reviews
Revises: 0007_phase7_corrections
"""
from alembic import op
from app.models import CodeReview, ReviewComment, IntegrationAuthorization, IntegrationRecord

revision='0008_phase8_reviews'
down_revision='0007_phase7_corrections'
branch_labels=None
depends_on=None
tables=[CodeReview.__table__,ReviewComment.__table__,IntegrationAuthorization.__table__,IntegrationRecord.__table__]

def upgrade():
    bind=op.get_bind()
    for table in tables: table.create(bind,checkfirst=True)

def downgrade():
    bind=op.get_bind()
    for table in reversed(tables): table.drop(bind,checkfirst=True)
