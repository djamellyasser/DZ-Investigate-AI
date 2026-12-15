from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd

from app.data_pipeline.behavior_engine import window


def analyze(tables, quality, config, figures_dir: Path):
    figures_dir.mkdir(parents=True, exist_ok=True)
    c, a, m, tx = (tables[name].to_pandas() for name in ("customers", "accounts", "merchants", "transactions"))
    start, end = window(config)
    dates = pd.date_range(start, end, inclusive="left", freq="D").normalize().unique()
    daily = tx.groupby(tx["timestamp"].dt.normalize()).size().reindex(dates, fill_value=0)
    frequencies = pd.DataFrame({
        "incoming": tx["receiver_account_id"].value_counts(),
        "outgoing": tx["sender_account_id"].value_counts(),
    }).reindex(a["account_id"]).fillna(0).astype(int)
    completed = tx[tx["transaction_status"] == "completed"]
    transfers = completed.dropna(subset=["sender_account_id", "receiver_account_id"])
    edges = transfers.groupby(["sender_account_id", "receiver_account_id"]).size().reset_index(name="count")
    graph = nx.from_pandas_edgelist(edges, "sender_account_id", "receiver_account_id",
                                    edge_attr="count", create_using=nx.DiGraph)
    graph.add_nodes_from(a["account_id"])

    fig, axes = plt.subplots(2, 2, figsize=(12, 9), layout="constrained")
    c["wilaya"].value_counts().sort_values().plot.barh(ax=axes[0, 0], title="Fictional customers by wilaya")
    c["customer_type"].value_counts().plot.bar(ax=axes[0, 1], title="Customer segments", rot=28)
    (c["monthly_income_dzd"] / 100).plot.hist(ax=axes[1, 0], bins=35, title="Monthly income (DZD)")
    (a["current_balance_dzd"] / 100).plot.hist(ax=axes[1, 1], bins=35, title="Closing balances (DZD)")
    save(fig, figures_dir / "customer_accounts.png")

    fig, axes = plt.subplots(2, 2, figsize=(12, 8), layout="constrained")
    daily.plot(ax=axes[0, 0], title="Attempted transactions per day")
    amounts = tx["amount_dzd"] / 100
    amounts.clip(upper=amounts.quantile(0.99)).plot.hist(ax=axes[0, 1], bins=40, title="Amounts in DZD (top 1% clipped)")
    tx["payment_channel"].value_counts().plot.bar(ax=axes[1, 0], title="Payment channels", rot=26)
    m["merchant_category"].value_counts().sort_values().plot.barh(ax=axes[1, 1], title="Merchant categories")
    save(fig, figures_dir / "transaction_activity.png")

    fig, axes = plt.subplots(1, 2, figsize=(12, 5), layout="constrained")
    frequencies.plot.hist(ax=axes[0], bins=35, alpha=0.58, title="Attempt frequencies per account")
    ranked = sorted(graph.degree(weight="count"), key=lambda item: (-item[1], item[0]))[:24]
    sample = graph.subgraph([node for node, _ in ranked])
    nx.draw_networkx(sample, pos=nx.spring_layout(sample, seed=config.random_seed % (2**32)),
                     with_labels=False, node_size=90, alpha=0.45, arrowsize=7, ax=axes[1])
    axes[1].set_title("Completed relationships among 24 most active accounts")
    save(fig, figures_dir / "account_relationships.png")

    fig, axes = plt.subplots(1, 2, figsize=(12, 5), layout="constrained")
    missing = pd.Series({name: sum(cols.values()) for name, cols in quality["missing_values"].items()})
    missing.plot.barh(ax=axes[0], title="Missing values by table (includes modeled nulls)")
    movement = quality["reconciliation"]
    values = pd.Series({
        "Duplicate IDs": sum(quality["duplicates"].values()),
        "Invalid transactions": quality["invalid_transactions"],
        "Reconciliation difference (centimes)": movement["difference_minor"],
    })
    values.plot.barh(ax=axes[1], title="Validation exceptions")
    axes[1].set_xlim(-0.05, max(1, values.max()))
    save(fig, figures_dir / "data_quality.png")

    statuses = {str(k): int(v) for k, v in tx["transaction_status"].value_counts().items()}
    return {
        "statuses": statuses,
        "channels": {str(k): int(v) for k, v in tx["payment_channel"].value_counts().items()},
        "customer_segments": {str(k): int(v) for k, v in c["customer_type"].value_counts().items()},
        "wilayas": {str(k): int(v) for k, v in c["wilaya"].value_counts().items()},
        "merchant_categories": {str(k): int(v) for k, v in m["merchant_category"].value_counts().items()},
        "daily_tx": {"min": int(daily.min()), "max": int(daily.max()), "median": float(daily.median())},
        "median_amount_minor": float(tx["amount_dzd"].median()),
        "median_income_minor": float(c["monthly_income_dzd"].median()),
        "median_balance_minor": float(a["current_balance_dzd"].median()),
        "customers_observed": int(a.loc[(frequencies.to_numpy() > 0).any(axis=1), "customer_id"].nunique()),
        "accounts_observed": int((frequencies > 0).any(axis=1).sum()),
        "graph": {"accounts": graph.number_of_nodes(), "directed_edges": graph.number_of_edges(),
                  "weak_components": nx.number_weakly_connected_components(graph)},
    }


def save(figure, path):
    figure.savefig(path, dpi=125)
    plt.close(figure)


def format_report(config, quality, stats, cases, checksums):
    start, end = window(config)
    counts = "\n".join(f"| {name.title()} | {value:,} |" for name, value in quality["row_counts"].items())
    statuses = "\n".join(f"| {name.title()} | {value:,} |" for name, value in stats["statuses"].items())
    channels = "\n".join(f"| {name} | {value:,} |" for name, value in stats["channels"].items())
    nulls = "\n".join(f"| {name} | {value:,} |" for name, value in quality["missing_values"]["transactions"].items() if value)
    ledger = quality["reconciliation"]
    hashes = "\n".join(f"| `{name}.parquet` | `{value}` |" for name, value in checksums.items())
    return f"""# DZ-BankSim data quality report

Generated from seed **{config.random_seed}**. The observation window is **{start.date()}** through **{(end - pd.Timedelta(days=1)).date()}** in Africa/Algiers. Every financial record is synthetic.

| Operational table | Rows |
| --- | ---: |
{counts}

| Transaction status | Rows |
| --- | ---: |
{statuses}

| Channel | Attempts |
| --- | ---: |
{channels}

Validation passed with **{sum(quality["duplicates"].values())}** duplicate identifiers and **{quality["invalid_transactions"]}** invalid transactions. Recorded failed and rejected attempts passed validation and left all balances unchanged.

| Expected nullable transaction field | Missing values |
| --- | ---: |
{nulls}

Source and destination nulls represent money entering or leaving the observed ledger. Merchant IDs are present for merchant and bill payments. Required fields across all five tables contain zero nulls.

| Reconciliation | Centimes |
| --- | ---: |
| Opening balance total | {ledger["opening_minor"]:,} |
| Net completed movement from external counterparties | {ledger["external_net_minor"]:,} |
| Closing balance total | {ledger["closing_minor"]:,} |
| Unreconciled difference | **{ledger["difference_minor"]:,}** |

- {stats["customers_observed"]:,} customers and {stats["accounts_observed"]:,} accounts have at least one attempted movement.
- The median attempted amount is {stats["median_amount_minor"] / 100:,.2f} DZD. Median monthly income is {stats["median_income_minor"] / 100:,.2f} DZD. Median closing balance is {stats["median_balance_minor"] / 100:,.2f} DZD.
- Daily attempts range from {stats["daily_tx"]["min"]:,} to {stats["daily_tx"]["max"]:,} with a median of {stats["daily_tx"]["median"]:,.0f}.
- The completed internal graph has {stats["graph"]["directed_edges"]:,} distinct directed account pairs and {stats["graph"]["weak_components"]:,} weak components, including isolates.
- {cases:,} fictional evaluation cases are stored outside the five operational Parquet files.

| Export | SHA-256 |
| --- | --- |
{hashes}

The machine-readable checks and figures are under `data/reports/`.
"""
