"""Index alert evidence retrieval and transaction reverse lookup."""
from alembic import op

revision = "0007_monitoring_indexes"
down_revision = "0006_monitoring"
branch_labels = None
depends_on = None

INDEXES = (
    ("ix_alert_rule_hits_alert", "alert_rule_hits", "alert_id"),
    ("ix_alert_source_references_alert", "alert_source_references", "alert_id"),
    ("ix_alert_transactions_transaction", "alert_transactions", "transaction_id"),
)


def upgrade():
    for index, table, column in INDEXES:
        op.create_index(index, table, [column], schema="banking")


def downgrade():
    for index, table, _ in reversed(INDEXES):
        op.drop_index(index, table_name=table, schema="banking")
