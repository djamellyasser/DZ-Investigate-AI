"""Provision durable LangGraph checkpoint tables as an explicit deployment step."""
import os

from app.orchestration.checkpoints import PostgresCheckpoints


def main():
    dsn = os.environ.get("INVESTIGATION_CHECKPOINT_DSN")
    if not dsn:
        raise SystemExit("Set INVESTIGATION_CHECKPOINT_DSN to the PostgreSQL session-pooler DSN.")
    PostgresCheckpoints(dsn).setup()
    print("LangGraph checkpoint schema is ready.")


if __name__ == "__main__":
    main()
