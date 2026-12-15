"""Store private regulatory conversations and analyst report sections."""
from alembic import op

revision = "0011_regulatory_chat"
down_revision = "0010_portal"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE portal.regulatory_chats (
            id uuid PRIMARY KEY, owner text NOT NULL, title text NOT NULL,
            mode text NOT NULL CHECK (mode IN ('historical','contemporary')),
            as_of date NOT NULL, language text NOT NULL CHECK (language IN ('auto','ar','fr','en')),
            updated_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ON portal.regulatory_chats(owner, updated_at DESC);
        CREATE TABLE portal.regulatory_turns (
            id uuid PRIMARY KEY, chat_id uuid NOT NULL REFERENCES portal.regulatory_chats(id) ON DELETE CASCADE,
            generation uuid NOT NULL, question text NOT NULL,
            status text NOT NULL CHECK (status IN ('generating','completed','stopped','failed')),
            answer jsonb NOT NULL DEFAULT '[]', sources jsonb NOT NULL DEFAULT '[]',
            limitations jsonb NOT NULL DEFAULT '[]', error text,
            created_at timestamptz NOT NULL DEFAULT now(), started_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ON portal.regulatory_turns(chat_id,created_at);
        CREATE UNIQUE INDEX ON portal.regulatory_turns(chat_id) WHERE status='generating';
        GRANT SELECT, INSERT, UPDATE, DELETE ON portal.regulatory_chats, portal.regulatory_turns TO dz_portal;
        ALTER TABLE portal.report_revisions ADD COLUMN sections jsonb NOT NULL DEFAULT '{}';
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM portal.regulatory_chats)
               OR EXISTS (SELECT FROM portal.report_revisions WHERE sections <> '{}') THEN
                RAISE EXCEPTION 'Export regulatory chats and report section edits first';
            END IF;
        END $$;
        DROP TABLE portal.regulatory_turns, portal.regulatory_chats;
        ALTER TABLE portal.report_revisions DROP COLUMN sections;
    """)
