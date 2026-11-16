"""Add a reversible visibility flag without removing any batch data."""

from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    # Some legacy test/partial databases stamped 0001 contain only a subset
    # of tables. Keep upgrades non-destructive in that situation.
    if "dataset_batch" not in sa.inspect(op.get_bind()).get_table_names():
        return
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("dataset_batch")}
    if "is_hidden" not in columns:
        op.add_column(
            "dataset_batch",
            sa.Column("is_hidden", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    indexes = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("dataset_batch")}
    if "ix_dataset_batch_is_hidden" not in indexes:
        op.create_index("ix_dataset_batch_is_hidden", "dataset_batch", ["is_hidden"])


def downgrade():
    if "dataset_batch" not in sa.inspect(op.get_bind()).get_table_names():
        return
    op.drop_index("ix_dataset_batch_is_hidden", table_name="dataset_batch")
    op.drop_column("dataset_batch", "is_hidden")
