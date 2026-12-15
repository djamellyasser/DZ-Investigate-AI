from collections import defaultdict
from datetime import datetime, timezone
from time import perf_counter

from sqlalchemy import insert, select, text

from app.models.investigation import Alert as AlertRow
from app.models.monitoring import AlertRuleHit, AlertSourceReference, AlertTransaction, MonitoringRun, MonitoringRunAlert
from app.monitoring.config import local
from app.monitoring.deduplication import SOURCE, digest

ALERT = AlertRow.__table__
RUN = MonitoringRun.__table__
RUN_ALERT = MonitoringRunAlert.__table__
HIT = AlertRuleHit.__table__
LINK = AlertTransaction.__table__
REFERENCE = AlertSourceReference.__table__

SOURCE_COLUMNS = {
    "account": "account_id", "customer": "customer_id", "kyc": "kyc_id",
    "financial": "financial_profile_id", "complaint": "complaint_id", "document": "document_id",
}
LOCK = text("SELECT pg_advisory_xact_lock(4822025)")


def referenced_transactions(alert, timestamps):
    kinds = defaultdict(set)
    for hit in alert.hits:
        for tid in hit.supporting_transaction_ids:
            kind = "observation" if hit.observation_period.start <= timestamps[tid] else "context"
            kinds[kind].add(tid)
        kinds["baseline"].update(hit.baseline_transaction_ids)
    return kinds


def reuse(connection, alert, observed, enabled):
    matches = connection.execute(select(ALERT.c.alert_id).where(ALERT.c.fingerprint == alert.fingerprint)).scalar_one_or_none()
    if matches or not enabled:
        return matches
    return connection.execute(text("""
        SELECT DISTINCT a.alert_id FROM banking.alerts a JOIN banking.alert_transactions t USING(alert_id)
        WHERE a.synthetic AND a.customer_id=:cid AND a.observation_start<:end AND :start<a.observation_end
          AND t.relationship_type IN ('observation','context') AND t.transaction_id=ANY(:ids)
        ORDER BY a.alert_id LIMIT 1
    """), {"cid": alert.customer_id, "start": alert.observation_period.start,
           "end": alert.observation_period.end, "ids": sorted(observed)}).scalar_one_or_none()


def insert_alert(connection, cfg, alert, kinds):
    connection.execute(insert(ALERT), dict(
        alert_id=alert.alert_id, account_id=alert.account_id, customer_id=alert.customer_id,
        triggering_transaction_id=alert.anchor_id, alert_type=alert.alert_type, priority=alert.priority,
        status="OPEN", trigger_reason=alert.trigger_reason, created_at=datetime.now(timezone.utc),
        fingerprint=alert.fingerprint, observation_start=alert.observation_period.start,
        observation_end=alert.observation_period.end, baseline_start=alert.baseline_period.start,
        baseline_end=alert.baseline_period.end, monitoring_timestamp=alert.monitoring_timestamp,
        triggered_rule_count=len(alert.hits), engine_version=cfg.engine.version, configuration_hash=cfg.digest,
        source=SOURCE, synthetic=True, priority_explanation=alert.priority_explanation,
    ))
    connection.execute(insert(HIT), [
        dict(rule_hit_id="DZ-HIT-" + digest([alert.alert_id, i])[:24], alert_id=alert.alert_id,
             rule_id=h.rule_id, rule_version=h.rule_version, entity_type=h.entity_type, entity_id=h.entity_id,
             observed_values=h.observed_value, baseline_values=h.baseline_value, comparison_method=h.comparison_method,
             trigger_reason=h.trigger_reason, limitations=h.limitations, result=h.model_dump(mode="json"))
        for i, h in enumerate(alert.hits)
    ])
    link_rows = [dict(alert_id=alert.alert_id, transaction_id=tid, relationship_type=kind)
                 for kind, ids in sorted(kinds.items()) for tid in sorted(ids)]
    connection.execute(insert(LINK), link_rows)
    refs = {(ref.kind, ref.identifier) for h in alert.hits for ref in h.supporting_record_references}
    # Uniform keys ensure nullable columns are handled consistently by executemany.
    base = dict.fromkeys(SOURCE_COLUMNS.values())
    connection.execute(insert(REFERENCE), [
        base | {SOURCE_COLUMNS[kind]: identifier, "alert_id": alert.alert_id,
                "reference_id": "DZ-REF-" + digest([alert.alert_id, kind, identifier])[:24]}
        for kind, identifier in sorted(refs)
    ])


def persist(connection, cfg, release, alerts, stats, begun, timestamps):
    started = perf_counter()
    run_id = "DZ-MON-" + digest([cfg.engine.version, cfg.digest, release])[:24]
    selection_hash = digest([alert.model_dump(mode="json") for alert in alerts])
    # Lock is taken before planning in the normal command, so selection sees all prior committed runs.
    connection.execute(LOCK)
    existing = connection.execute(select(RUN).where(RUN.c.monitoring_run_id == run_id)).mappings().one_or_none()
    if existing:
        if existing["selection_hash"] != selection_hash:
            raise ValueError("Monitoring replay differs from the registered deterministic selection")
        return run_id, {"mode": "unchanged", "inserted": 0, "selected": existing["selected_count"],
                        "persistence_seconds": perf_counter() - started}

    links = {}
    reused_evidence = defaultdict(list)
    generated = 0
    for alert in alerts:
        kinds = referenced_transactions(alert, timestamps)
        existing_id = reuse(connection, alert, kinds["observation"] | kinds["context"], cfg.output.deduplication_enabled)
        aid = existing_id or alert.alert_id
        if existing_id is None:
            insert_alert(connection, cfg, alert, kinds)
            generated += 1
        links.setdefault(aid, existing_id is not None)
        if existing_id is not None:
            reused_evidence[aid].append(alert.model_dump(mode="json"))
    completed = datetime.now(timezone.utc)
    elapsed = perf_counter() - started
    metadata = stats | {"coalesced_existing": len(alerts) - len(links),
                        "reused_distinct": sum(links.values()), "config": cfg.model_dump(mode="json"),
                        "alert_insert_seconds": elapsed}
    connection.execute(insert(RUN), dict(
        monitoring_run_id=run_id, engine_version=cfg.engine.version, configuration_hash=cfg.digest, release_sha256=release,
        monitoring_start=local(cfg.monitoring.observation_start), monitoring_end=local(cfg.monitoring.observation_end_exclusive),
        started_at=begun, completed_at=completed, execution_status="COMPLETED", candidate_count=stats["candidate_count"],
        generated_alert_count=generated, deduplicated_count=stats["deduplicated_count"], selected_count=len(links),
        execution_metadata=metadata, selection_hash=selection_hash,
    ))
    if links:
        connection.execute(insert(RUN_ALERT), [
            dict(monitoring_run_id=run_id, alert_id=aid, reused=reused, selection_rank=rank,
                 selection_evidence=reused_evidence[aid])
            for rank, (aid, reused) in enumerate(links.items(), start=1)
        ])
    return run_id, {"mode": "persisted", "inserted": generated, "selected": len(links),
                    "persistence_seconds": perf_counter() - started}


def summaries(connection, run_id):
    started = perf_counter()
    selected = (select(ALERT, RUN_ALERT.c.reused, RUN_ALERT.c.selection_rank)
                .join(RUN_ALERT, ALERT.c.alert_id == RUN_ALERT.c.alert_id)
                .where(RUN_ALERT.c.monitoring_run_id == run_id).order_by(RUN_ALERT.c.selection_rank))
    alerts = [dict(row) for row in connection.execute(selected).mappings()]
    hits = [dict(row) for row in connection.execute(
        select(HIT).join(RUN_ALERT, HIT.c.alert_id == RUN_ALERT.c.alert_id)
        .where(RUN_ALERT.c.monitoring_run_id == run_id).order_by(HIT.c.alert_id, HIT.c.rule_hit_id)
    ).mappings()]
    links = [dict(row) for row in connection.execute(
        select(LINK).join(RUN_ALERT, LINK.c.alert_id == RUN_ALERT.c.alert_id)
        .where(RUN_ALERT.c.monitoring_run_id == run_id).order_by(LINK.c.alert_id, LINK.c.transaction_id)
    ).mappings()]
    return alerts, hits, links, perf_counter() - started
