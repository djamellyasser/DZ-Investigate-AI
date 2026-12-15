"""Persist report language and translated analysis per immutable revision."""
from alembic import op

revision = "0014_report_language"
down_revision = "0013_investigation_indexes"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE portal.report_revisions
            ADD COLUMN language text NOT NULL DEFAULT 'en'
                CHECK (language IN ('en','fr')),
            ADD COLUMN analysis jsonb;
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM portal.report_revisions WHERE analysis IS NOT NULL) THEN
                RAISE EXCEPTION 'Export report language revisions before downgrade';
            END IF;
        END $$;
        ALTER TABLE portal.report_revisions DROP COLUMN analysis, DROP COLUMN language;
    """)
