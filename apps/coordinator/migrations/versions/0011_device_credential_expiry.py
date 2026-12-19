"""Expire local agent credentials while preserving existing devices."""
from alembic import op
import sqlalchemy as sa

revision='0011_device_credential_expiry'
down_revision='0010_browser_devices'
branch_labels=None
depends_on=None

def upgrade():
    if 'credential_expires_at' not in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('devices')}:
        op.add_column('devices',sa.Column('credential_expires_at',sa.DateTime(timezone=True),nullable=True))

def downgrade():
    op.drop_column('devices','credential_expires_at')
