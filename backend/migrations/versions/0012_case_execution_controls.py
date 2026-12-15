"""Persist cooperative workflow pause requests."""
from alembic import op

revision = "0012_case_execution_controls"
down_revision = "0011_regulatory_chat"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE portal.cases DROP CONSTRAINT cases_alert_id_analyst_key;
        CREATE INDEX ON portal.cases(alert_id,analyst,created_at DESC);
        ALTER TABLE portal.cases ADD COLUMN cancel_requested boolean NOT NULL DEFAULT false;
        ALTER TABLE portal.cases DROP CONSTRAINT cases_status_check;
        ALTER TABLE portal.cases ADD CHECK (status IN
            ('queued','running','paused','failed','awaiting_review','changes_requested','reviewed'));
    """)


def downgrade():
    op.execute("""
        ALTER TABLE portal.cases ADD UNIQUE(alert_id,analyst);
        DROP INDEX portal.cases_alert_id_analyst_created_at_idx;
        UPDATE portal.cases SET status='failed' WHERE status='paused';
        ALTER TABLE portal.cases DROP CONSTRAINT cases_status_check;
        ALTER TABLE portal.cases ADD CHECK (status IN
            ('queued','running','failed','awaiting_review','changes_requested','reviewed'));
        ALTER TABLE portal.cases DROP COLUMN cancel_requested;
    """)
