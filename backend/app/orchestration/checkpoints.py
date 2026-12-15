"""PostgreSQL checkpoint and call accounting for a dedicated workflow database."""
from contextlib import contextmanager
import os

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


class PostgresCheckpoints:
    def __init__(self, dsn):
        self.dsn = dsn

    def _connect(self):
        options = conninfo_to_dict(self.dsn)
        if os.getenv("VERCEL") == "1":
            options["sslmode"] = "require"
        return psycopg.connect(**options, autocommit=True, prepare_threshold=None,
                               row_factory=dict_row, connect_timeout=5,
                               options="-c statement_timeout=15000 -c lock_timeout=5000")

    def setup(self):
        with self._connect() as conn:
            # Serialize the checkpointer's DDL migrations across service instances.
            conn.execute("SELECT pg_advisory_lock(941270)")
            PostgresSaver(conn).setup()
            conn.execute("""
                CREATE TABLE IF NOT EXISTS investigation_execution (
                    thread_id uuid PRIMARY KEY,
                    binding text NOT NULL,
                    expires_at double precision NOT NULL,
                    usage jsonb NOT NULL DEFAULT '{}'
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS investigation_tool_cache (
                    thread_id uuid REFERENCES investigation_execution(thread_id) ON DELETE CASCADE,
                    call_key text NOT NULL,
                    result jsonb NOT NULL,
                    PRIMARY KEY (thread_id, call_key)
                )
            """)

    @contextmanager
    def thread(self, thread_id):
        # The lock connection stays open through invoke, including all parallel nodes.
        with self._connect() as conn, self._connect() as checkpoint_conn:
            acquired = conn.execute("SELECT pg_try_advisory_lock(hashtextextended(%s, 941271)) AS acquired",
                                    (thread_id,)).fetchone()["acquired"]
            if not acquired:
                raise RuntimeError("Investigation execution is already in progress.")
            yield PostgresSaver(checkpoint_conn), Journal(conn, thread_id)


class Journal:
    def __init__(self, connection, thread_id):
        self.connection, self.thread_id = connection, thread_id

    def load(self, binding, expires_at, *, create):
        if create:
            self.connection.execute(
                "INSERT INTO investigation_execution(thread_id, binding, expires_at) VALUES (%s,%s,%s) "
                "ON CONFLICT DO NOTHING", (self.thread_id, binding, expires_at))
        row = self.connection.execute(
            "SELECT binding, expires_at, usage FROM investigation_execution WHERE thread_id=%s",
            (self.thread_id,)).fetchone()
        if row is None or row["binding"] != binding:
            raise PermissionError("Investigation thread is unavailable for this scope.")
        rows = self.connection.execute(
            "SELECT call_key, result FROM investigation_tool_cache WHERE thread_id=%s",
            (self.thread_id,)).fetchall()
        return row["expires_at"], row["usage"], {x["call_key"]: x["result"] for x in rows}

    def save(self, usage, key, result):
        with self.connection.transaction():
            self.connection.execute("UPDATE investigation_execution SET usage=%s WHERE thread_id=%s",
                                    (Jsonb(usage), self.thread_id))
            if key is not None:
                self.connection.execute(
                    "INSERT INTO investigation_tool_cache(thread_id, call_key, result) VALUES (%s,%s,%s) "
                    "ON CONFLICT DO NOTHING", (self.thread_id, key, Jsonb(result)))
