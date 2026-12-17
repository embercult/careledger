"""Routing: normalised fact columns, read B result, layouts (trust), report layout fingerprint.

Revision ID: 0004
"""
from alembic import op

revision = "0004"
down_revision = "0003"

UPGRADE = r"""
ALTER TABLE facts ADD COLUMN analyte_key TEXT;
ALTER TABLE facts ADD COLUMN loinc TEXT;
ALTER TABLE facts ADD COLUMN value_type TEXT;
ALTER TABLE facts ADD COLUMN value_num DOUBLE PRECISION;
ALTER TABLE facts ADD COLUMN unit_canonical TEXT;
ALTER TABLE facts ADD COLUMN value_canonical DOUBLE PRECISION;
ALTER TABLE facts ADD COLUMN read_b JSONB;
ALTER TABLE reports ADD COLUMN layout_fingerprint TEXT;
CREATE TABLE layouts (
    fingerprint TEXT NOT NULL,
    lab_name TEXT,
    clean_verified_reports INTEGER DEFAULT '0' NOT NULL,
    trusted BOOLEAN DEFAULT false NOT NULL,
    trusted_at TIMESTAMP WITH TIME ZONE,
    revoked_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (fingerprint)
);
CREATE INDEX ix_reports_layout ON reports (layout_fingerprint);
"""


def upgrade() -> None:
    op.execute(UPGRADE)


def downgrade() -> None:
    op.execute("DROP TABLE layouts; DROP INDEX IF EXISTS ix_reports_layout; ALTER TABLE reports DROP COLUMN layout_fingerprint; "
               "ALTER TABLE facts DROP COLUMN analyte_key, DROP COLUMN loinc, DROP COLUMN value_type, DROP COLUMN value_num, "
               "DROP COLUMN unit_canonical, DROP COLUMN value_canonical, DROP COLUMN read_b;")
