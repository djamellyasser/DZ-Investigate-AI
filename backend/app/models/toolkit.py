from sqlalchemy import CheckConstraint, DateTime, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB

from app.db.base import Base
from app.models.common import col, key, table


class InvestigationDraft(Base):
    __table__ = table(
        "investigation_drafts", key("draft_id"),
        col("alert_id", fk="alerts.alert_id"),
        col("investigation_id", fk="investigations.investigation_id", nullable=True),
        col("owner_identity"), col("revision", Integer), col("draft_status"),
        col("payload", JSONB), col("updated_at", DateTime(timezone=True)),
        UniqueConstraint("alert_id", "investigation_id", "owner_identity", postgresql_nulls_not_distinct=True),
        CheckConstraint("revision > 0 AND draft_status IN ('DRAFT','READY_FOR_REVIEW')"),
    )
