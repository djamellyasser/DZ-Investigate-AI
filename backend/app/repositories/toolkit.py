from contextlib import contextmanager
import json

from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import build_engine
from app.repositories.banking import BankingRepository


def toolkit_engines(settings=None):
    settings = settings or get_settings()
    variants = []
    for value in (settings.toolkit_reader_database_url, settings.toolkit_draft_database_url):
        selected = settings if value is None else settings.model_copy(update={
            "database_url": value, "postgres_host": None, "postgres_port": None,
        })
        variants.append(build_engine(selected))
    return variants


@contextmanager
def connect(engine, *, writer=False, timeout=10):
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn, conn.begin():
        if not writer:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
        conn.exec_driver_sql("SET LOCAL ROLE dz_toolkit_draft_writer" if writer else "SET LOCAL ROLE dz_toolkit_reader")
        conn.execute(text("SELECT set_config('statement_timeout', :timeout, true)"), {"timeout": f"{timeout * 1000}ms"})
        yield conn


class ToolkitRepository:
    """Fixed parameterized projections. No user input is treated as SQL text."""

    def __init__(self, connection):
        self.connection = connection
        self.query_count = 0
        self.history = BankingRepository(self)

    def execute(self, statement, params=None):
        self.query_count += 1
        return self.connection.execute(statement, params or {})

    def scalar(self, statement, **params):
        return self.execute(text(statement), params).scalar_one()

    def alert(self, alert_id, cutoff=None, limit=0):
        return self.scalar("SELECT toolkit_read.alert_at(:id,:cutoff,:limit)", id=alert_id, cutoff=cutoff, limit=limit)

    def activity(self, ids, start, end, filters, limit, before=None):
        before_at, before_id = before or (None, None)
        return list(self.execute(text("""
            SELECT * FROM toolkit_read.activity(CAST(:ids AS text[]), :start,:end,
                 CAST(:filters AS jsonb), CAST(:before_at AS timestamptz),:before_id,:limit)
        """), {"ids": list(ids), "start": start, "end": end, "filters": json.dumps(filters),
               "before_at": before_at, "before_id": before_id, "limit": limit}).scalars())

    def account_context(self, aid, context):
        return self.scalar("SELECT toolkit_read.account_context(:id,:day)", id=aid, day=context.safe_day)

    def financial(self, context):
        return list(self.execute(text("SELECT * FROM toolkit_read.financial(:cid,:day)"),
                                 {"cid": context.customer_id, "day": context.safe_day}).scalars())

    def profile_refs(self, pid, context, offset, limit):
        return [dict(r) for r in self.execute(text("""
            SELECT * FROM toolkit_read.profile_refs(:pid,:cid,:day,:cutoff,:offset,:limit)
        """), {"pid": pid, "cid": context.customer_id, "day": context.safe_day, "cutoff": context.as_of,
               "offset": offset, "limit": limit}).mappings()]

    def missing(self, context):
        return list(self.execute(text("SELECT * FROM toolkit_read.missing_documents(:cid,:day)"),
                                 {"cid": context.customer_id, "day": context.safe_day}).scalars())

    def resolve(self, refs, context):
        return list(self.execute(text("""
            SELECT toolkit_read.resolve(x.kind,x.id,:aid,:cid,CAST(:ids AS text[]),:cutoff,:day)
            FROM unnest(CAST(:kinds AS text[]),CAST(:references AS text[]))
              WITH ORDINALITY AS x(kind,id,position) ORDER BY x.position
        """), {"kinds": [r.source_type for r in refs], "references": [r.record_id for r in refs],
               "aid": context.alert_id, "cid": context.customer_id, "ids": list(context.account_ids),
               "cutoff": context.as_of, "day": context.safe_day}).scalars())
