"""Support ordered tenant reads, event timelines and queue claims."""

from alembic import op

revision = "1e842acb9052"
down_revision = "608ef09f4cc1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "ix_datasets_project_page", "datasets", ["organization_id", "project_id", "created_at", "id"]
    )
    op.create_index("ix_runs_tenant_page", "runs", ["organization_id", "created_at", "id"])
    op.create_index(
        "ix_recipe_revisions_history",
        "recipe_revisions",
        ["organization_id", "recipe_id", "created_at", "id"],
    )
    op.create_index("ix_webhook_deliveries_due", "webhook_deliveries", ["status", "next_attempt_at", "id"])
    op.create_index("ix_outbox_pending", "outbox", ["dispatched", "created_at", "id"])
    op.create_index("ix_run_events_timeline", "run_events", ["run_id", "created_at", "id"])
    op.create_index("ix_sessions_expiration", "sessions", ["expires_at"])


def downgrade():
    op.drop_index("ix_sessions_expiration", table_name="sessions")
    op.drop_index("ix_run_events_timeline", table_name="run_events")
    op.drop_index("ix_outbox_pending", table_name="outbox")
    op.drop_index("ix_webhook_deliveries_due", table_name="webhook_deliveries")
    op.drop_index("ix_recipe_revisions_history", table_name="recipe_revisions")
    op.drop_index("ix_runs_tenant_page", table_name="runs")
    op.drop_index("ix_datasets_project_page", table_name="datasets")
