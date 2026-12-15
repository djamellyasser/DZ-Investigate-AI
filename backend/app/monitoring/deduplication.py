from collections import defaultdict
from hashlib import sha256
import json

from app.monitoring.prioritization import ORDER, prioritize
from app.monitoring.schemas import Alert, Period

SOURCE = "synthetic:dz-banksim:phase4"


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def grouping(hits, enabled):
    """Group overlapping customer-window hits that share observed transaction evidence."""
    parents = list(range(len(hits)))
    seen = defaultdict(list)

    def root(item):
        while parents[item] != item:
            parents[item] = parents[parents[item]]
            item = parents[item]
        return item

    for idx, hit in enumerate(hits):
        keys = hit.supporting_transaction_ids if enabled else [hit.anchor_id]
        for tid in keys:
            key = (hit.customer_id, tid)
            for previous in seen[key]:
                other = hits[previous]
                if hit.observation_period.start < other.observation_period.end and other.observation_period.start < hit.observation_period.end:
                    parents[root(idx)] = root(previous)
            seen[key].append(idx)
    groups = defaultdict(list)
    for idx, hit in enumerate(hits):
        groups[root(idx)].append(hit)
    return list(groups.values())


def alerts_from(hits, enabled):
    alerts = []
    for group in grouping(hits, enabled):
        group.sort(key=lambda h: (-ORDER[h.technical_priority], -h.strength, h.rule_id, h.account_id, h.entity_id))
        primary = group[0]
        priority, explanation = prioritize(group)
        observation = Period(start=min(h.observation_period.start for h in group),
                             end=max(h.observation_period.end for h in group))
        baseline = Period(start=min(h.baseline_period.start for h in group),
                          end=min(h.baseline_period.end for h in group))
        fingerprint = digest([primary.customer_id, primary.anchor_id])
        alerts.append(Alert(
            alert_id="DZ-ALT-" + fingerprint[:24], fingerprint=fingerprint,
            customer_id=primary.customer_id, account_id=primary.account_id,
            alert_type=primary.rule_id, priority=priority, priority_explanation=explanation,
            trigger_reason=primary.trigger_reason, observation_period=observation,
            baseline_period=baseline, monitoring_timestamp=observation.end,
            anchor_id=primary.anchor_id, hits=group,
        ))
    ranked = sorted(alerts, key=lambda a: (-ORDER[a.priority], -max(h.strength for h in a.hits),
                                           a.monitoring_timestamp, a.alert_id))
    canonical = {}
    for alert in ranked:
        canonical.setdefault(alert.fingerprint, alert)
    return list(canonical.values())


def select(alerts, target, cover_rules):
    chosen = {}
    if cover_rules:
        for rule in sorted({h.rule_id for a in alerts for h in a.hits}):
            item = next(a for a in alerts if any(h.rule_id == rule for h in a.hits))
            if len(chosen) < target:
                chosen.setdefault(item.alert_id, item)
    for item in alerts:
        if len(chosen) >= target:
            break
        chosen.setdefault(item.alert_id, item)
    return [a for a in alerts if a.alert_id in chosen]
