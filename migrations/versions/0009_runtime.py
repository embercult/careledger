"""Step 10: a quota wait is its own attempt outcome, and a document whose step gave up says so (decision 075).

Adds `deferred` to attempt_outcome and moves the quota waits recorded so far (outcome `error`, error text starting
"deferred:") onto it. Documents whose step already gave up are marked `dead` ("Could not be read").

Revision ID: 0009
"""
from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade() -> None:
    with op.get_context().autocommit_block():  # a new enum value can only be used once it is committed
        op.execute("ALTER TYPE attempt_outcome ADD VALUE IF NOT EXISTS 'deferred'")
    op.execute("UPDATE step_attempts SET outcome = 'deferred' WHERE outcome = 'error' AND error LIKE 'deferred:%'")
    op.execute("UPDATE documents SET status = 'dead' WHERE status IN ('received', 'processing') AND EXISTS "
               "(SELECT 1 FROM steps s WHERE s.document_id = documents.id AND s.status = 'dead')")


def downgrade() -> None:
    op.execute("UPDATE step_attempts SET outcome = 'error' WHERE outcome = 'deferred'")
    op.execute("ALTER TYPE attempt_outcome RENAME TO attempt_outcome_0009")
    op.execute("CREATE TYPE attempt_outcome AS ENUM ('ok', 'error', 'lease_lost')")
    op.execute("ALTER TABLE step_attempts ALTER COLUMN outcome TYPE attempt_outcome "
               "USING outcome::text::attempt_outcome")
    op.execute("DROP TYPE attempt_outcome_0009")
