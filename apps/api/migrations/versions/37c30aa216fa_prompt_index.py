"""Index prompt identities separately from exact payload hashes."""

import sqlalchemy as sa
from alembic import op

revision = "37c30aa216fa"
down_revision = "1e842acb9052"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("search_entries", sa.Column("prompt_key", sa.String(64), nullable=True))
    op.create_index("ix_search_prompt", "search_entries", ["organization_id", "prompt_key"])


def downgrade():
    op.drop_index("ix_search_prompt", table_name="search_entries")
    op.drop_column("search_entries", "prompt_key")
