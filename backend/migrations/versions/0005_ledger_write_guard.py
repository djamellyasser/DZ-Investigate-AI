"""Protect attached evidence from post-import ledger mutations."""
from alembic import op

revision = "0005_ledger_write_guard"
down_revision = "0004_import_lock"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE FUNCTION banking.protect_transaction() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
        BEGIN
            RAISE EXCEPTION USING ERRCODE = '55000', MESSAGE = 'Banking transactions are append-only';
        END;
        $$;
        REVOKE ALL ON FUNCTION banking.protect_transaction() FROM PUBLIC;
        CREATE TRIGGER transactions_append_only BEFORE UPDATE OR DELETE OR TRUNCATE
        ON banking.transactions FOR EACH STATEMENT EXECUTE FUNCTION banking.protect_transaction();
    """)


def downgrade():
    op.execute("DROP TRIGGER transactions_append_only ON banking.transactions")
    op.execute("DROP FUNCTION banking.protect_transaction()")
