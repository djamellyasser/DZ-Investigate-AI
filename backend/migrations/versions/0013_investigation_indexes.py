"""Index append-only investigation projections and recorded history."""

from alembic import op

revision = "0013_investigation_indexes"
down_revision = "0012_case_execution_controls"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE INDEX investigation_events_by_kind ON portal.events (case_id, kind, seq)")
    op.execute("CREATE INDEX investigation_events_by_time ON portal.events (case_id, created_at, seq)")
    op.execute("""
        CREATE TABLE portal.evidence_verifications (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            case_id uuid NOT NULL,
            fact_id text NOT NULL,
            actor text NOT NULL,
            cutoff timestamptz NOT NULL,
            result jsonb NOT NULL,
            checked_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            FOREIGN KEY (case_id, fact_id) REFERENCES portal.evidence(case_id, fact_id)
        );
        CREATE INDEX ON portal.evidence_verifications(case_id, fact_id, id DESC);
        GRANT SELECT, INSERT ON portal.evidence_verifications TO dz_portal;
        GRANT USAGE ON SEQUENCE portal.evidence_verifications_id_seq TO dz_portal;
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM portal.evidence_verifications) THEN
                RAISE EXCEPTION 'Export evidence verification history before downgrading';
            END IF;
        END $$;
        DROP TABLE portal.evidence_verifications;
    """)
    op.execute("DROP INDEX portal.investigation_events_by_time")
    op.execute("DROP INDEX portal.investigation_events_by_kind")
