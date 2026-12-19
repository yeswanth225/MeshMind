"""Network Lab messages and demo jobs."""
from alembic import op
from app.models import DemoMessage, DemoJob, DemoBatch

revision='0009_network_lab'
down_revision='0008_phase8_reviews'
branch_labels=None
depends_on=None
tables=[DemoMessage.__table__,DemoJob.__table__,DemoBatch.__table__]

def upgrade():
    bind=op.get_bind()
    for table in tables: table.create(bind,checkfirst=True)

def downgrade():
    bind=op.get_bind()
    for table in reversed(tables): table.drop(bind,checkfirst=True)
