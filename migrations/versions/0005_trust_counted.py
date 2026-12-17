"""Reports remember whether they already counted towards their layout's trust.

Revision ID: 0005
"""
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    op.execute("ALTER TABLE reports ADD COLUMN trust_counted BOOLEAN DEFAULT false NOT NULL")


def downgrade() -> None:
    op.execute("ALTER TABLE reports DROP COLUMN trust_counted")
