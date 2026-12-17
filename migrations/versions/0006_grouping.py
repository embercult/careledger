"""Step 5: reports are formed from pages by header; duplicates, amendments and "same report?" questions.

Revision ID: 0006
"""
from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    op.execute("ALTER TYPE review_kind ADD VALUE IF NOT EXISTS 'grouping'")
    op.execute("DROP INDEX IF EXISTS uq_reports_document")
    op.execute("CREATE INDEX ix_reports_document ON reports (document_id)")
    op.execute("ALTER TABLE pages ADD COLUMN header JSONB")
    op.execute("ALTER TABLE reports ADD COLUMN header_name TEXT, ADD COLUMN content_signature TEXT, "
               "ADD COLUMN duplicate_of UUID REFERENCES reports (id), ADD COLUMN amends UUID REFERENCES reports (id), "
               "ADD COLUMN grouped BOOLEAN DEFAULT false NOT NULL")
    op.execute("ALTER TABLE review_items ADD COLUMN other_report_id UUID REFERENCES reports (id)")
    op.execute("CREATE INDEX ix_reports_signature ON reports (content_signature)")


def downgrade() -> None:
    op.execute("DROP INDEX ix_reports_signature")
    op.execute("ALTER TABLE review_items DROP COLUMN other_report_id")
    op.execute("ALTER TABLE reports DROP COLUMN grouped, DROP COLUMN amends, DROP COLUMN duplicate_of, "
               "DROP COLUMN content_signature, DROP COLUMN header_name")
    op.execute("ALTER TABLE pages DROP COLUMN header")
    op.execute("DROP INDEX ix_reports_document")
    op.execute("CREATE UNIQUE INDEX uq_reports_document ON reports (document_id)")
