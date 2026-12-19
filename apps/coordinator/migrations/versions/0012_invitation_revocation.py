"""Allow host to revoke pending membership invitations."""
from alembic import op
import sqlalchemy as sa

revision='0012_invitation_revocation'
down_revision='0011_device_credential_expiry'
branch_labels=None
depends_on=None

def upgrade():
    if 'revoked_at' not in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('invitations')}:
        op.add_column('invitations',sa.Column('revoked_at',sa.DateTime(timezone=True),nullable=True))

def downgrade():
    op.drop_column('invitations','revoked_at')
