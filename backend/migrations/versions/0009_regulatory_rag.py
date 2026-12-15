"""Add the isolated regulatory corpus and restricted research projections."""
from pathlib import Path

from alembic import op
from app.models.regulatory import TABLES

revision = "0009_regulatory_rag"
down_revision = "0008_investigation_toolkit"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE SCHEMA regulatory")
    for table in TABLES:
        table.create(op.get_bind())
    op.execute((Path(__file__).resolve().parents[1] / "sql/0009_regulatory.sql").read_text())


def downgrade():
    op.execute("""
        DO $$ BEGIN IF EXISTS(SELECT FROM regulatory.versions) THEN
          RAISE EXCEPTION 'Regulatory editions exist; refusing downgrade';
        END IF; END $$;
        DROP SCHEMA regulatory_read CASCADE;
    """)
    for table in reversed(TABLES):
        table.drop(op.get_bind())
    op.execute("DROP SCHEMA regulatory")
