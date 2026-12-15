"""Add an explicit as-of query boundary for investigation readers."""
from pathlib import Path

from alembic import op

revision = "0003_historical_reads"
down_revision = "0002_banking"
branch_labels = None
depends_on = None


def upgrade():
    sql = Path(__file__).resolve().parents[1] / "sql" / "0003_historical_reads.sql"
    op.execute(sql.read_text(encoding="utf-8"))


def downgrade():
    for name, signature in (
        ("customer_at", "text,timestamptz"), ("accounts_at", "text,timestamptz"),
        ("account_at", "text,timestamptz"), ("transactions_at", "text,timestamptz,timestamptz,text,text[],integer"),
        ("kyc_at", "text,timestamptz"), ("documents_at", "text,timestamptz"),
        ("complaints_at", "text,timestamptz"), ("financial_at", "text,timestamptz"),
        ("counterparties_at", "text,timestamptz,timestamptz"), ("totals_at", "text,timestamptz,timestamptz"),
    ):
        op.execute(f"DROP FUNCTION banking_read.{name}({signature})")
    op.execute("DROP SCHEMA banking_read")
