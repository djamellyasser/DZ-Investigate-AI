"""Create normalized banking and investigation storage."""
from pathlib import Path

from alembic import op

revision = "0002_banking"
down_revision = "0001_enable_vector"
branch_labels = None
depends_on = None
SQL = Path(__file__).resolve().parents[1] / "sql"


def upgrade():
    op.execute((SQL / "0002_banking.sql").read_text(encoding="utf-8"))


def downgrade():
    op.execute((SQL / "0002_banking_down.sql").read_text(encoding="utf-8"))
