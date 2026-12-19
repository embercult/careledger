"""Step 10 review: the 72 h quota-wait clock lives on the step, so requeue can restart it (decision 075).

Revision ID: 0011
"""
from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    op.execute("ALTER TABLE steps ADD COLUMN quota_since TIMESTAMPTZ")
    op.execute("UPDATE steps s SET quota_since = (SELECT min(a.started_at) FROM step_attempts a "
               "WHERE a.step_id = s.id AND a.outcome = 'deferred') WHERE s.status = 'queued'")


def downgrade() -> None:
    op.execute("ALTER TABLE steps DROP COLUMN quota_since")
