import argparse
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from sqlalchemy import select, text

from app.core.config import ROOT, get_settings
from app.db.session import build_engine
from app.monitoring.alert_engine import run
from app.monitoring.config import DEFAULT, ZONE
from app.monitoring.persistence import LOCK, RUN, persist, summaries
from app.monitoring.repository import MonitoringRepository

REPORTS = ROOT / "data/reports/phase4"
REVISION = "0007_monitoring_indexes"


def arguments(description, *, generation=False):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--config", type=Path, default=DEFAULT)
    if generation:
        parser.add_argument("--dry-run", action="store_true")
    else:
        parser.add_argument("--run-id")
    return parser.parse_args()


@contextmanager
def monitoring_connection(*, read_only, engine=None):
    owns_engine = engine is None
    if owns_engine:
        settings = get_settings()
        if settings.monitoring_database_url is not None:
            settings = settings.model_copy(update={"database_url": settings.monitoring_database_url,
                                                 "postgres_host": None, "postgres_port": None})
        engine = build_engine(settings)
    try:
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection, connection.begin():
            if read_only:
                connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            connection.exec_driver_sql("SET LOCAL ROLE dz_monitoring_writer")
            if not read_only:
                connection.execute(LOCK)
            revision = connection.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one()
            if revision not in {REVISION, "0008_investigation_toolkit", "0009_regulatory_rag", "0010_portal", "0011_regulatory_chat", "0012_case_execution_controls", "0013_investigation_indexes", "0014_report_language"}:
                raise ValueError(f"Monitoring requires revision {REVISION}")
            yield connection
    finally:
        if owns_engine:
            engine.dispose()


def assert_ledger(ledger):
    if ledger["mismatch_count"] != 0 or ledger["difference_centimes"] != 0 or not ledger["transaction_count"]:
        raise ValueError("The original ledger did not reconcile")


def validate_run(connection, repo, run_id, expected_ledger=None):
    record = connection.execute(select(RUN).where(RUN.c.monitoring_run_id == run_id)).mappings().one()
    checks = repo.validate(run_id)
    if checks["selected"] != record["selected_count"] or any(
        checks[key] for key in ("transaction_errors", "source_reference_errors", "incomplete_alerts")
    ):
        raise ValueError(f"Monitoring evidence validation failed: {checks}")
    after = repo.ledger()
    assert_ledger(after)
    reference = expected_ledger or record["execution_metadata"]["ledger_before"]
    if reference != after or record["execution_metadata"]["ledger_before"] != after:
        raise ValueError("The ledger fingerprint differs from the recorded monitoring baseline")
    return {"valid": True, "reference_checks": checks, "ledger": after, "ledger_unchanged": True,
            "revision": REVISION, "monitoring_run_id": run_id}


def report_alerts(connection, run_id):
    alerts, hits, links, elapsed = summaries(connection, run_id)
    by_alert = {}
    for hit in hits:
        by_alert.setdefault(hit["alert_id"], []).append(hit["rule_id"])
    observed = {}
    for link in links:
        if link["relationship_type"] != "baseline":
            observed.setdefault(link["alert_id"], set()).add(link["transaction_id"])
    examples = [{
        "alert_id": a["alert_id"], "alert_type": a["alert_type"], "technical_priority": a["priority"],
        "status": a["status"], "triggered_rules": sorted(set(by_alert.get(a["alert_id"], []))),
        "trigger_reason": a["trigger_reason"], "priority_explanation": a["priority_explanation"],
        "supporting_transaction_ids": sorted(observed.get(a["alert_id"], set())),
        "decision": None,
    } for a in alerts[:5]]
    return {
        "alerts": len(alerts), "by_type": dict(Counter(a["alert_type"] for a in alerts)),
        "by_priority": dict(Counter(a["priority"] for a in alerts)),
        "by_rule": dict(Counter(h["rule_id"] for h in hits)),
        "rules_per_alert": [len(set(by_alert.get(a["alert_id"], []))) for a in alerts],
        "transactions_per_alert": [len(observed.get(a["alert_id"], set())) for a in alerts],
        "by_observation_start": dict(Counter(a["observation_start"].astimezone(ZONE).date().isoformat() for a in alerts)),
        "examples": examples, "retrieval_seconds": elapsed,
    }


def generate(cfg, *, dry_run, engine=None):
    started = perf_counter()
    clock = datetime.now(timezone.utc)
    with monitoring_connection(read_only=dry_run, engine=engine) as connection:
        repo = MonitoringRepository(connection)
        before = repo.ledger()
        assert_ledger(before)
        release, selected, stats, timestamps = run(repo, cfg)
        stats["ledger_before"] = before
        if dry_run:
            if repo.ledger() != before:
                raise ValueError("Ledger fingerprint changed during dry-run")
            return {"mode": "dry-run", "configuration_hash": cfg.digest, "statistics": stats,
                    "by_priority": dict(Counter(a.priority for a in selected)),
                    "by_rule": dict(Counter(h.rule_id for a in selected for h in a.hits)),
                    "ledger_unchanged": True, "total_seconds": perf_counter() - started}
        run_id, outcome = persist(connection, cfg, release, selected, stats, clock, timestamps)
        validation = validate_run(connection, repo, run_id, before)
        distribution = report_alerts(connection, run_id)
    return {"configuration_hash": cfg.digest, "statistics": stats, "persistence": outcome,
            "validation": validation, "distribution": distribution, "total_seconds": perf_counter() - started}


def inspect(run_id=None, *, cfg=None, sensitivity=False):
    with monitoring_connection(read_only=True) as connection:
        repo = MonitoringRepository(connection)
        query = select(RUN)
        if run_id is not None:
            query = query.where(RUN.c.monitoring_run_id == run_id)
        elif cfg is not None:
            query = query.where(RUN.c.configuration_hash == cfg.digest)
        record = connection.execute(query.order_by(RUN.c.completed_at.desc(), RUN.c.monitoring_run_id).limit(1)).mappings().one()
        identity = record["monitoring_run_id"]
        result = {"statistics": record["execution_metadata"], "distribution": report_alerts(connection, identity),
                  "validation": validate_run(connection, repo, identity), "generated_alert_count": record["generated_alert_count"]}
        if sensitivity:
            rule = cfg.rules["R01"].model_copy(update={"ratio_bps": cfg.rules["R01"].ratio_bps + 5000})
            varied = cfg.model_copy(update={"rules": cfg.rules | {"R01": rule}})
            _, alerts, stats, _ = run(repo, varied)
            result["sensitivity"] = {"changed": "R01 ratio floor + 5000 basis points",
                                     "configuration_hash": varied.digest,
                                     "candidate_count": stats["candidate_count"], "selected_count": len(alerts),
                                     "triggered": {name: counts.get("triggered", 0) for name, counts in stats["rule_coverage"].items()}}
        return result
