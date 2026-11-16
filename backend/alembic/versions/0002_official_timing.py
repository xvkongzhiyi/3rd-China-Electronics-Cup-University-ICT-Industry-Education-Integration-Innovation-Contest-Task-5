"""Record the processing clock independently of worker queue start time."""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    # 0001 historically creates metadata; fresh installs may already have it.
    if 'import_completed_at' not in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('ingestion_job')}:
        op.add_column('ingestion_job', sa.Column('import_completed_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('ingestion_job', 'import_completed_at')
