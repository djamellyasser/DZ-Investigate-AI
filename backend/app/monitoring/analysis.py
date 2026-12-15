from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from app.monitoring.prioritization import ORDER


def plot(report, figures: Path):
    figures.mkdir(parents=True, exist_ok=True)
    stats, distribution = report["statistics"], report["distribution"]
    fig, axes = plt.subplots(1, 3, figsize=(14, 4), layout="constrained")
    bar(axes[0], distribution["by_priority"], "Technical priority", ["LOW", "MEDIUM", "HIGH", "CRITICAL"])
    bar(axes[1], distribution["by_type"], "Primary rule", sorted(distribution["by_type"]))
    bar(axes[2], distribution["by_observation_start"], "Observation window start",
        sorted(distribution["by_observation_start"]))
    save(fig, figures / "alert_distribution.png")

    fig, axes = plt.subplots(1, 3, figsize=(15, 4), layout="constrained")
    coverage = stats["rule_coverage"]
    bar(axes[0], {rule: counts.get("triggered", 0) for rule, counts in coverage.items()},
        "Triggered candidates", sorted(coverage))
    bar(axes[1], {rule: counts.get("insufficient_data", 0) + counts.get("missing_information", 0)
                  for rule, counts in coverage.items()}, "Insufficient or missing data", sorted(coverage))
    axes[2].hist(distribution["transactions_per_alert"], bins=12, color="#356779")
    axes[2].set_title("Supporting transactions per alert")
    axes[2].set_xlabel("Distinct observation and context transactions")
    save(fig, figures / "rule_coverage.png")


def bar(ax, counts, title, order):
    ax.bar(order, [counts.get(key, 0) for key in order], color="#356779")
    ax.set_title(title)
    ax.tick_params(axis="x", labelrotation=45)


def save(fig, path):
    fig.savefig(path, dpi=130)
    plt.close(fig)


def markdown(report):
    stats, dist, val = report["statistics"], report["distribution"], report["validation"]
    rows = ["# Phase 4 monitoring analysis", "",
            f"Run `{val['monitoring_run_id']}` evaluated {stats['monitored_accounts']:,} accounts "
            f"and {stats['monitored_transactions']:,} transactions.",
            "",
            f"The engine triggered {stats['candidate_count']:,} rule hits and removed {stats['deduplicated_count']:,} "
            f"duplicates during grouping. The run selected {val['reference_checks']['selected']:,} alerts.",
            "",
            "| Technical priority | Alerts |", "| --- | ---: |"]
    rows.extend(f"| {priority} | {dist['by_priority'].get(priority, 0)} |" for priority in ORDER)
    rows += ["", "| Rule | Evaluated | Triggered | Insufficient | Missing | Selected hits |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for rule, counts in stats["rule_coverage"].items():
        rows.append(f"| {rule} | {counts['evaluated']} | {counts.get('triggered', 0)} | "
                    f"{counts.get('insufficient_data', 0)} | {counts.get('missing_information', 0)} | {dist['by_rule'].get(rule, 0)} |")
    if "sensitivity" in report:
        sensitivity = report["sensitivity"]
        rows += ["", "## Read-only sensitivity", "",
                 f"{sensitivity['changed']}. Candidates changed from {stats['candidate_count']} to "
                 f"{sensitivity['candidate_count']}. The alternative selected {sensitivity['selected_count']} "
                 "and wrote no monitoring records."]
    return "\n".join(rows) + "\n"
