"""Scoped toolkit read functions and isolated investigation draft storage."""
from pathlib import Path

from alembic import op

revision = "0008_investigation_toolkit"
down_revision = "0007_monitoring_indexes"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[1] / "sql/0008_toolkit.sql").read_text(encoding="utf-8"))


def downgrade():
    op.execute("""
        DO $$ BEGIN IF EXISTS(SELECT FROM banking.investigation_drafts) THEN
          RAISE EXCEPTION 'Investigation drafts exist; refusing downgrade'; END IF;
        END $$;
        DROP SCHEMA toolkit_draft CASCADE;
        DROP SCHEMA toolkit_read CASCADE;
        DROP TABLE banking.investigation_drafts;
    """)
