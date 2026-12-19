"""One-use browser invites and browser computation tasks."""
from alembic import op
import sqlalchemy as sa
from app.models import BrowserTask

revision='0010_browser_devices'
down_revision='0009_network_lab'
branch_labels=None
depends_on=None

def upgrade():
    if 'kind' not in {column['name'] for column in sa.inspect(op.get_bind()).get_columns('invitations')}:
        op.add_column('invitations',sa.Column('kind',sa.String(length=20),nullable=False,server_default='MEMBER'))
    BrowserTask.__table__.create(op.get_bind(),checkfirst=True)

def downgrade():
    BrowserTask.__table__.drop(op.get_bind(),checkfirst=True)
    op.drop_column('invitations','kind')
