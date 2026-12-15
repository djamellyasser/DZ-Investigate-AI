from collections import Counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def summarize(data, cases, validation):
    current = [row for row in data["kyc_profiles"] if row["is_current"]]
    docs = data["documents"]
    snapshots = data["financial_profiles"]
    return {
        "kyc_current": len(current), "kyc_historical": len(data["kyc_profiles"]) - len(current),
        "kyc_statuses": dict(Counter(row["verification_status"] for row in current)),
        "kyc_missing_employer_when_employed": sum(row["employer_name"] is None and
                                                row["employment_status"] == "employed" for row in current),
        "document_types": dict(Counter(row["document_type"] for row in docs)),
        "document_statuses": dict(Counter(row["document_status"] for row in docs)),
        "financial_coverage": dict(Counter(row["history_status"] for row in snapshots)),
        "financial_customers": len({row["customer_id"] for row in snapshots}),
        "complaint_types": dict(Counter(row["complaint_type"] for row in data["customer_complaints"])),
        "complaint_statuses": dict(Counter(row["complaint_status"] for row in data["customer_complaints"])),
        "evaluation_case_count": len(cases),
        "validation": validation,
    }


def figures(data, summary, output):
    output.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4), layout="constrained")
    bars(summary["kyc_statuses"], axes[0], "Current KYC verification status")
    bars(summary["document_statuses"], axes[1], "Document status at release")
    save(fig, output / "verification_and_availability.png")

    fig, axes = plt.subplots(1, 2, figsize=(13, 6), layout="constrained")
    bars(summary["document_types"], axes[0], "Supporting document types")
    bars(summary["complaint_types"], axes[1], "Complaint categories")
    save(fig, output / "documents_and_complaints.png")

    profile = pd.DataFrame(data["financial_profiles"])
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), layout="constrained")
    medians = profile.groupby("profile_period_end")[[
        "declared_monthly_income_centimes", "observed_average_monthly_inflow_centimes",
        "observed_average_monthly_outflow_centimes",
    ]].median().div(100)
    medians.columns = ["Declared income", "Observed inflow", "Observed outflow"]
    medians.plot(ax=axes[0], marker="o", title="Median customer amounts by snapshot (DZD)", rot=20)
    bars(summary["financial_coverage"], axes[1], "Financial snapshot coverage")
    save(fig, output / "financial_activity.png")
    return medians


def bars(counts, ax, title):
    if counts:
        pd.Series(counts, dtype="int64").sort_values().plot.barh(ax=ax)
    ax.set_title(title)
    ax.set_xlabel("Records")


def save(fig, path):
    fig.savefig(path, dpi=125)
    plt.close(fig)


def report(summary):
    checks = summary["validation"]
    contents = [
        "# DZ-BankSim Phase 2 quality report",
        "",
        f"Validation {'passed' if checks['valid'] else 'failed'}. "
        f"Phase 1 preservation {'passed' if checks['phase1_unchanged'] else 'failed'}.",
        "",
        "| Output | Records |",
        "| --- | ---: |",
        *[f"| {name} | {value:,} |" for name, value in checks["row_counts"].items()],
        f"| PDF samples | {checks['pdf_count']:,} |",
        f"| Isolated evaluation cases | {summary['evaluation_case_count']:,} |",
        "",
        f"Current KYC coverage is {summary['kyc_current']:,} customers. "
        f"There are {summary['kyc_historical']:,} historical versions. "
        f"Missing employer names among employed customers total {summary['kyc_missing_employer_when_employed']:,}.",
        "",
        f"Phase 1 balance reconciliation difference is {checks['phase1_reconciliation']['difference_minor']:,} centimes. "
        f"Validation exceptions total {sum(checks['errors'].values()):,}.",
        "",
    ]
    for key in ("kyc_statuses", "document_statuses", "financial_coverage", "complaint_statuses"):
        contents += [f"## {key.replace('_', ' ').capitalize()}", "", "| Category | Records |", "| --- | ---: |",
                     *[f"| {name} | {value:,} |" for name, value in sorted(summary[key].items())], ""]
    return "\n".join(contents)
