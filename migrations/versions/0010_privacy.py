"""Step 10: privacy (decision 074). A refused document is `refused`, not `rejected` (that word is a caregiver's ruling
on a value); an erased document is `erased`; a stranger's WhatsApp number is no longer kept, only a keyed hash.

Strangers recorded so far lose their number (there is no key in the database to hash it with).

Revision ID: 0010
"""
from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade() -> None:
    op.execute("ALTER TYPE document_status RENAME VALUE 'rejected' TO 'refused'")
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE document_status ADD VALUE IF NOT EXISTS 'erased'")
    op.execute("ALTER TABLE whatsapp_inbox ALTER COLUMN family_phone DROP NOT NULL")
    op.execute("ALTER TABLE whatsapp_inbox ADD COLUMN stranger_hash TEXT")
    op.execute("UPDATE whatsapp_inbox SET family_phone = NULL WHERE status = 'ignored'")


def downgrade() -> None:
    op.execute("UPDATE whatsapp_inbox SET family_phone = '' WHERE family_phone IS NULL")
    op.execute("ALTER TABLE whatsapp_inbox DROP COLUMN stranger_hash")
    op.execute("ALTER TABLE whatsapp_inbox ALTER COLUMN family_phone SET NOT NULL")
    op.execute("UPDATE documents SET status = 'dead' WHERE status = 'erased'")
    op.execute("ALTER TYPE document_status RENAME TO document_status_0010")
    op.execute("CREATE TYPE document_status AS ENUM ('received', 'refused', 'processing', 'done', 'dead')")
    op.execute("ALTER TABLE documents ALTER COLUMN status TYPE document_status USING status::text::document_status")
    op.execute("DROP TYPE document_status_0010")
    op.execute("ALTER TYPE document_status RENAME VALUE 'refused' TO 'rejected'")
