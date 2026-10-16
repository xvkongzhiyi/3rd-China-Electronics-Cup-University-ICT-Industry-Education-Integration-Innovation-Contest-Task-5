"""Retain unrounded line prices while preserving cent-based analytics contracts."""
from alembic import op
import sqlalchemy as sa
revision='0003'
down_revision='0002'
branch_labels=None
depends_on=None

def upgrade():
    columns={c['name'] for c in sa.inspect(op.get_bind()).get_columns('line_item')}
    if 'unit_price_raw' not in columns:op.add_column('line_item',sa.Column('unit_price_raw',sa.Text(),nullable=True))
    if 'price_amount_unit' not in columns:op.add_column('line_item',sa.Column('price_amount_unit',sa.String(32),nullable=True))

def downgrade():
    op.drop_column('line_item','price_amount_unit')
    op.drop_column('line_item','unit_price_raw')
