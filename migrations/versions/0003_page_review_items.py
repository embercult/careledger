"""Page-level review items (a page the model could not read, or with no rows) that a person can dismiss.

Revision ID: 0003
"""
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.execute("ALTER TYPE review_kind ADD VALUE IF NOT EXISTS 'page'")
    op.execute("ALTER TABLE review_items ADD COLUMN page_id BIGINT REFERENCES pages (id)")


def downgrade() -> None:
    op.execute("ALTER TABLE review_items DROP COLUMN page_id")
