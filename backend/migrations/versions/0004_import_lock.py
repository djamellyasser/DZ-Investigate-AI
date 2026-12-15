"""Allow a controlled importer to serialize imports without UPDATE privilege."""
from alembic import op

revision = "0004_import_lock"
down_revision = "0003_historical_reads"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE FUNCTION banking.lock_import() RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
        BEGIN
            PERFORM pg_advisory_xact_lock(3843032025);
            LOCK TABLE banking.institutions, banking.customers, banking.accounts, banking.merchants,
              banking.transactions, banking.kyc_profiles, banking.financial_profiles, banking.account_profiles,
              banking.documents, banking.customer_complaints, banking.financial_profile_transactions,
              banking.import_runs IN SHARE ROW EXCLUSIVE MODE;
        END;
        $$;
        REVOKE ALL ON FUNCTION banking.lock_import() FROM PUBLIC;
    """)


def downgrade():
    op.execute("DROP FUNCTION banking.lock_import()")
