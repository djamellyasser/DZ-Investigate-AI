"""Store portal sessions, investigation evidence, events and report revisions."""
from alembic import op

revision = "0010_portal"
down_revision = "0009_regulatory_rag"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        DO $$ BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'dz_portal') THEN
                CREATE ROLE dz_portal NOLOGIN;
            END IF;
        END $$;
        CREATE SCHEMA portal;
        CREATE TABLE portal.sessions (
            digest text PRIMARY KEY, principal text NOT NULL, expires_at timestamptz NOT NULL
        );
        CREATE TABLE portal.cases (
            id uuid PRIMARY KEY, alert_id text NOT NULL REFERENCES banking.alerts(alert_id),
            analyst text NOT NULL, cutoff timestamptz NOT NULL,
            status text NOT NULL CHECK (status IN ('queued','running','failed','awaiting_review','changes_requested','reviewed')),
            created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
            summary jsonb NOT NULL DEFAULT '{}', UNIQUE(alert_id, analyst)
        );
        CREATE TABLE portal.events (
            seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            case_id uuid NOT NULL REFERENCES portal.cases(id), kind text NOT NULL,
            payload jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp()
        );
        CREATE INDEX ON portal.events (case_id, seq);
        CREATE TABLE portal.evidence (
            case_id uuid NOT NULL REFERENCES portal.cases(id), fact_id text NOT NULL,
            fact jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(case_id,fact_id)
        );
        CREATE TABLE portal.report_revisions (
            case_id uuid NOT NULL REFERENCES portal.cases(id), version integer NOT NULL,
            author text NOT NULL, title text NOT NULL, observations text NOT NULL,
            review jsonb, created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(case_id,version)
        );
        GRANT USAGE ON SCHEMA portal, banking, banking_read, regulatory TO dz_portal;
        GRANT SELECT, INSERT, UPDATE, DELETE ON portal.sessions TO dz_portal;
        GRANT SELECT, INSERT, UPDATE ON portal.cases TO dz_portal;
        GRANT SELECT, INSERT ON portal.events, portal.evidence, portal.report_revisions TO dz_portal;
        GRANT USAGE ON ALL SEQUENCES IN SCHEMA portal TO dz_portal;
        GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA banking_read TO dz_portal;
        GRANT SELECT ON regulatory.versions, regulatory.chunks, regulatory.ingestion_runs TO dz_portal;
        GRANT SELECT ON banking.alerts, banking.customers, banking.accounts, banking.kyc_profiles,
          banking.financial_profiles, banking.transactions, banking.customer_complaints, banking.documents TO dz_portal;
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM portal.cases) THEN
                RAISE EXCEPTION 'Export portal investigations and audit records before removing portal storage';
            END IF;
        END $$;
        DROP SCHEMA portal CASCADE;
    """)
